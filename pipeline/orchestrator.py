"""Main pipeline — ties scraping, matching, scoring, and LLM together."""

from __future__ import annotations

import asyncio
import hashlib
import logging
from typing import Any

from config.config_loader import extract_brand_display_name, get_brand, resolve_search_scope
from database import crud
from database.database import get_db, init_db
from matching.match_aggregator import MatchAggregator
from pipeline.deduplicator import deduplicate_listings
from pipeline.price_baseline import build_peer_authentic_proxy, median_listing_price
from rag.indexer import AuthenticIndexer
from rag.llm_analyzer import LLMAnalyzer
from scrapers.scraper_registry import get_scrapers_for_scope
from scoring.fake_scorer import FakeScorer
from origcheck.types import SearchResult

logger = logging.getLogger(__name__)


class PipelineOrchestrator:
    def __init__(self) -> None:
        self.matcher = MatchAggregator()
        self.scorer = FakeScorer()
        self.llm = LLMAnalyzer()
        self.indexer = AuthenticIndexer()

    def _search_id(self, query: str, category: str) -> str:
        raw = f"{query.lower().strip()}:{category}"
        return hashlib.sha256(raw.encode()).hexdigest()[:32]

    async def _scrape_platform(self, scraper, query: str, limit: int) -> tuple[str, list, str | None]:
        source = scraper.platform_id
        try:
            results = await asyncio.wait_for(scraper.search(query, limit=limit), timeout=90)
            await scraper.close()
            return source, results, None
        except asyncio.TimeoutError:
            logger.error("Platform scrape timeout %s", source)
            try:
                await scraper.close()
            except Exception:
                pass
            return source, [], "timeout"
        except Exception as e:
            logger.error("Platform scrape failed %s: %s", source, e)
            try:
                await scraper.close()
            except Exception:
                pass
            return source, [], str(e)

    async def _scrape_brand(self, scraper, query: str, limit: int) -> tuple[str, list, str | None]:
        source = f"official_{scraper.brand_id}"
        try:
            results = await asyncio.wait_for(scraper.search(query, limit=limit), timeout=90)
            await scraper.close()
            return source, results, None
        except Exception as e:
            logger.error("Brand scrape failed %s: %s", scraper.brand_id, e)
            try:
                await scraper.close()
            except Exception:
                pass
            return source, [], str(e)

    async def run_search(
        self,
        query: str,
        category: str | None = None,
        brand: str | None = None,
        platforms: list[str] | None = None,
        limit_per_source: int = 8,
        use_cache: bool = True,
    ) -> dict[str, Any]:
        init_db()
        scope = resolve_search_scope(query, category, brand, platforms)
        resolved_category = scope["category"]
        search_id = self._search_id(query, resolved_category)

        with get_db() as db:
            if use_cache:
                cached = crud.get_cached_search(db, query, resolved_category)
                if cached:
                    listings = crud.get_listings_for_search(db, query, resolved_category)
                    if listings:
                        return self._build_response_from_db(db, query, scope, listings)

        scrapers = get_scrapers_for_scope(scope["platforms"], scope["brands"], resolved_category)
        scrape_stats: dict[str, dict] = {}

        platform_tasks = [
            self._scrape_platform(s, query, limit_per_source) for s in scrapers["platforms"]
        ]
        brand_tasks = [
            self._scrape_brand(s, query, limit_per_source) for s in scrapers["brands"]
        ]

        all_batches = await asyncio.gather(*platform_tasks, *brand_tasks)
        listings = []
        for source, batch, error in all_batches:
            scrape_stats[source] = {"count": len(batch), "error": error}
            listings.extend(batch)

        # Web discovery fallback — finds products when marketplace search is blocked
        try:
            from scrapers.web_discovery import discover_listings
            discovered = await asyncio.to_thread(
                discover_listings, query, limit_per_source, resolved_category
            )
            scrape_stats["web_discovery"] = {"count": len(discovered), "error": None}
            listings.extend(discovered)
        except Exception as e:
            logger.warning("Web discovery in search failed: %s", e)
            scrape_stats["web_discovery"] = {"count": 0, "error": str(e)}

        listings = deduplicate_listings(listings)
        brand_display = scope.get("brand_display") or extract_brand_display_name(scope.get("brand"), query)

        for listing in listings:
            listing.category = listing.category or resolved_category
            if not listing.brand:
                listing.brand = brand_display

        authentic_dicts = self._index_authentic_listings(listings, scope["brands"], resolved_category)
        peer_proxy = build_peer_authentic_proxy(listings)
        median_price = median_listing_price(listings)

        search_results: list[dict] = []

        with get_db() as db:
            for listing in listings:
                auth_products = [a for a in authentic_dicts if not listing.is_official]
                match = self.matcher.match_listing(listing, auth_products) if auth_products else None

                authentic = None
                if match and match.matched_authentic_id:
                    authentic = next((a for a in authentic_dicts if a["id"] == match.matched_authentic_id), None)
                if not authentic and peer_proxy and not listing.is_official:
                    authentic = peer_proxy

                risk = self.scorer.score(
                    listing,
                    authentic=authentic,
                    brand_name=brand_display,
                    brand_id=scope.get("brand"),
                    category=resolved_category,
                    peer_median_price=median_price,
                )

                verdict = None
                if risk.overall_score >= self.scorer.settings.llm_min_risk_for_verdict:
                    verdict = self.llm.analyze(listing, risk, authentic)

                auth_id = match.matched_authentic_id if match else None
                if listing.is_official and scope.get("brand"):
                    saved = crud.save_authentic_product(db, scope["brand"], listing)
                    auth_id = saved.id

                saved_listing = crud.save_listing(db, listing, search_id, auth_id)
                crud.save_risk_score(db, saved_listing.id, risk)
                if verdict:
                    crud.save_verdict(db, saved_listing.id, verdict)

                sr = SearchResult(listing, match, risk, verdict)
                result_dict = sr.to_dict()
                result_dict["listing_id"] = saved_listing.id
                search_results.append(result_dict)

            crud.save_search_cache(db, query, resolved_category, scope["platforms"], len(search_results))

        search_results.sort(key=lambda x: (x.get("risk") or {}).get("overall_score", 0), reverse=True)

        return {
            "query": query,
            "scope": scope,
            "result_count": len(search_results),
            "scrape_stats": scrape_stats,
            "median_price": median_price,
            "results": search_results,
            "message": (
                "No listings found. Platforms may have blocked the scrape — try again or reduce sources."
                if not search_results else None
            ),
        }

    def _index_authentic_listings(self, listings, brand_ids: list[str], category: str) -> list[dict]:
        authentic_dicts = []
        seen_ids: set[str] = set()

        for listing in listings:
            if listing.is_official:
                brand_id = next(
                    (b for b in brand_ids if b in listing.platform),
                    brand_ids[0] if brand_ids else "unknown",
                )
                product_id = hashlib.sha256(f"{brand_id}:{listing.name}".encode()).hexdigest()[:32]
                if product_id in seen_ids:
                    continue
                seen_ids.add(product_id)
                d = {
                    "id": product_id,
                    "brand_id": brand_id,
                    "name": listing.name,
                    "category": listing.category,
                    "price": listing.price,
                    "mrp": listing.mrp,
                    "description": listing.description,
                    "ingredients": listing.ingredients,
                    "images": listing.images,
                }
                self.indexer.index_product(d)
                authentic_dicts.append(d)

        cat = category if category != "general" else "beauty"
        with get_db() as db:
            for row in crud.get_authentic_products_by_category(db, cat):
                if row.id not in seen_ids:
                    seen_ids.add(row.id)
                    authentic_dicts.append({
                        "id": row.id,
                        "brand_id": row.brand_id,
                        "name": row.name,
                        "category": row.category,
                        "price": row.price,
                        "mrp": row.mrp,
                        "description": row.description,
                        "ingredients": row.ingredients,
                        "images": row.images or [],
                        "authorised_sellers": row.authorised_sellers or [],
                    })
        return authentic_dicts

    def _build_response_from_db(self, db, query, scope, listings) -> dict:
        results = []
        for row in listings:
            risk = row.risk_score
            verdict = row.verdict
            match_data = None
            if row.authentic_product:
                match_data = {
                    "matched_authentic_id": row.authentic_product.id,
                    "matched_authentic_name": row.authentic_product.name,
                    "is_likely_match": True,
                }
            results.append({
                "listing_id": row.id,
                "listing": {
                    "id": row.id,
                    "name": row.name,
                    "price": row.price,
                    "mrp": row.mrp,
                    "platform": row.platform,
                    "url": row.url,
                    "seller_name": row.seller_name,
                    "seller_rating": row.seller_rating,
                    "review_count": row.review_count,
                    "images": row.images or [],
                    "brand": row.brand,
                    "category": row.category,
                    "is_official": row.is_official,
                },
                "match": match_data,
                "risk": {
                    "overall_score": risk.overall_score,
                    "risk_label": risk.risk_label,
                    "triggered_flags": risk.triggered_flags or [],
                    "signals": [],
                } if risk else None,
                "verdict": {
                    "verdict_text": verdict.verdict_text,
                    "verdict_label": verdict.verdict_label,
                    "confidence": verdict.confidence,
                    "evidence_points": verdict.evidence_points or [],
                    "recommended_action": verdict.recommended_action,
                } if verdict else None,
            })
        return {
            "query": query,
            "scope": scope,
            "result_count": len(results),
            "cached": True,
            "results": sorted(
                results,
                key=lambda x: (x.get("risk") or {}).get("overall_score", 0),
                reverse=True,
            ),
        }
