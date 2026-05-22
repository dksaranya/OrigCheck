"""URL-based analysis — scrape reference link, compare across platforms."""

from __future__ import annotations

import asyncio
import hashlib
import logging
from typing import Any

from config.config_loader import detect_brand, extract_brand_display_name, resolve_search_scope
from database import crud
from database.database import get_db, init_db
from matching.match_aggregator import MatchAggregator
from pipeline.deduplicator import deduplicate_listings
from pipeline.product_variant import enrich_listing_pack_size
from pipeline.relevance_filter import filter_relevant_listings, pick_best_official_candidate, reference_pack_label
from pipeline.url_parser import build_search_query_from_name, is_valid_product_url, parse_product_url
from scrapers.http_search import optimize_search_query
from scrapers.http_fetcher import slug_to_product_name
from scrapers.page_specs import enrich_from_product_page
from rag.indexer import AuthenticIndexer
from rag.llm_analyzer import LLMAnalyzer
from scoring.authenticity_classifier import classify_listing, classify_pasted_link, split_marketplace_results
from scoring.fake_scorer import FakeScorer
from scrapers.scraper_registry import get_brand_scraper, get_last_scraper_error, get_scraper_for_url, get_scrapers_for_scope
from origcheck.types import FakeRiskResult, ProductListing, SearchResult

logger = logging.getLogger(__name__)


class UrlAnalysisOrchestrator:
    def __init__(self) -> None:
        self.matcher = MatchAggregator()
        self.scorer = FakeScorer()
        self.llm = LLMAnalyzer()
        self.indexer = AuthenticIndexer()

    def _search_id(self, url: str) -> str:
        return hashlib.sha256(url.strip().lower().encode()).hexdigest()[:32]

    async def _scrape_reference(self, url: str, category: str) -> tuple[ProductListing | None, dict, str | None]:
        scraper, parsed = get_scraper_for_url(url, category)
        if not scraper:
            from scrapers.http_product import fetch_product_page

            detail = get_last_scraper_error()
            host = parsed.get("host", "unknown")
            try:
                listing = await asyncio.to_thread(
                    fetch_product_page,
                    url,
                    parsed.get("platform_id") or "",
                    category,
                )
            except Exception as e:
                listing = None
                logger.debug("Generic HTTP product fetch failed: %s", e)

            if listing and listing.name:
                is_brand_official_url = parsed.get("source_type") == "brand_official"
                listing.is_official = is_brand_official_url
                listing.metadata["is_reference"] = True
                listing.metadata["reference_url"] = url
                listing.metadata["source_platform"] = parsed.get("platform_id", "unknown")
                if not listing.mrp:
                    listing.mrp = listing.price
                listing = enrich_listing_pack_size(listing, url)
                if not listing.metadata.get("pack_size_value"):
                    try:
                        listing = await asyncio.to_thread(enrich_from_product_page, listing, url, category)
                    except Exception as e:
                        logger.debug("Reference page enrich failed: %s", e)
                return listing, parsed, None

            if detail and "No module named" in detail:
                pkg = detail.split("'")[1] if "'" in detail else "dependencies"
                return None, parsed, (
                    f"Server missing Python package ({pkg}). "
                    f"Run: pip install -r requirements.txt"
                )
            return None, parsed, (
                f"Could not load scraper for {host}"
                + (f": {detail}" if detail else "")
            )

        try:
            listing = await asyncio.wait_for(scraper.scrape_product(url), timeout=90)
            await scraper.close()
        except Exception as e:
            logger.exception("Reference scrape failed: %s", e)
            try:
                await scraper.close()
            except Exception:
                pass
            return None, parsed, str(e)

        if not listing or not listing.name:
            return None, parsed, None  # caller may fall back to URL slug

        is_brand_official_url = parsed.get("source_type") == "brand_official"
        listing.is_official = is_brand_official_url
        listing.metadata["is_reference"] = True
        listing.metadata["reference_url"] = url
        listing.metadata["source_platform"] = parsed.get("platform_id", "unknown")
        if not listing.mrp:
            listing.mrp = listing.price
        listing = enrich_listing_pack_size(listing, url)
        if not listing.metadata.get("pack_size_value"):
            try:
                listing = await asyncio.to_thread(enrich_from_product_page, listing, url, category)
            except Exception as e:
                logger.debug("Reference page enrich failed: %s", e)
        return listing, parsed, None

    async def _scrape_official_product(
        self,
        brand_id: str,
        product_url: str,
        reference: ProductListing,
        category: str,
    ) -> ProductListing | None:
        """Scrape one official-store product page; Shopify variants match reference pack."""
        from scrapers.brand_http import fetch_shopify_product

        scraper = get_brand_scraper(brand_id)
        if not scraper:
            return None

        listing: ProductListing | None = None
        if "/products/" in product_url:
            try:
                listing = await asyncio.to_thread(
                    fetch_shopify_product,
                    product_url,
                    scraper.brand_name,
                    scraper.platform_id,
                    category,
                    reference,
                )
            except Exception as e:
                logger.debug("Shopify official fetch failed %s: %s", product_url, e)

        if not listing or not listing.name:
            try:
                listing = await asyncio.wait_for(
                    scraper.scrape_product(product_url, match_listing=reference),
                    timeout=60,
                )
            except TypeError:
                listing = await asyncio.wait_for(scraper.scrape_product(product_url), timeout=60)
            except Exception as e:
                logger.debug("Official scrape failed %s: %s", product_url, e)
                listing = None
            finally:
                try:
                    await scraper.close()
                except Exception:
                    pass

        if listing and listing.name:
            listing.is_official = True
            listing.metadata["is_brand_official"] = True
            listing.brand = listing.brand or scraper.brand_name
            listing.category = category
            return enrich_listing_pack_size(listing, product_url)
        return None

    async def _enrich_listing_from_page(
        self, listing: ProductListing, category: str
    ) -> ProductListing:
        """Fetch product page when search card lacks pack size or price."""
        needs = (
            listing.metadata.get("search_snapshot")
            or not listing.metadata.get("pack_size_value")
            or listing.price <= 0
        )
        if not needs or not listing.url:
            return enrich_listing_pack_size(listing, listing.url)
        try:
            return await asyncio.to_thread(enrich_from_product_page, listing, listing.url, category)
        except Exception as e:
            logger.debug("Listing enrich failed %s: %s", listing.url, e)
            return enrich_listing_pack_size(listing, listing.url)

    @staticmethod
    def _reference_from_url_slug(url: str, parsed: dict) -> ProductListing | None:
        name = slug_to_product_name(url)
        if not name or len(name) < 5:
            return None
        pid = None
        import re
        m = re.search(r"/p/(\d+)", url)
        if m:
            pid = m.group(1)
        platform = parsed.get("platform_id", "unknown")
        if str(platform).startswith("official_"):
            platform = str(platform)
        is_official_url = parsed.get("source_type") == "brand_official"
        return enrich_listing_pack_size(
            ProductListing(
                name=name,
                price=0.0,
                mrp=None,
                platform=platform if platform else "reference",
                category="beauty",
                url=url,
                product_id=pid or "",
                is_official=is_official_url,
                metadata={"is_reference": True, "source": "url_slug", "reference_url": url},
            ),
            url,
        )

    async def _scrape_platform(self, scraper, query: str, limit: int) -> tuple[str, list, str | None]:
        source = scraper.platform_id
        queries = [query]
        short = optimize_search_query(query)
        if short.lower() != query.lower():
            queries.append(short)

        for q in queries:
            try:
                results = await asyncio.wait_for(scraper.search(q, limit=limit), timeout=90)
                if results:
                    await scraper.close()
                    return source, results, None
            except asyncio.TimeoutError:
                logger.error("Platform scrape timeout %s", source)
            except Exception as e:
                logger.error("Platform scrape failed %s: %s", source, e)

        try:
            await scraper.close()
        except Exception:
            pass
        return source, [], None

    async def _discover_via_web(
        self, query: str, category: str, limit: int = 8
    ) -> tuple[list[ProductListing], dict]:
        """Find product pages via web search, then scrape detail pages for richer signals."""
        from scrapers.web_discovery import discover_listings, discover_product_urls

        hits = await asyncio.to_thread(discover_product_urls, query, limit)
        if not hits:
            light = await asyncio.to_thread(discover_listings, query, limit, category)
            return light, {"count": len(light), "error": None, "mode": "web_search"}

        sem = asyncio.Semaphore(3)
        enriched: list[ProductListing] = []

        async def enrich_one(hit: dict) -> ProductListing | None:
            async with sem:
                hit_url = hit["url"]
                scraper, _ = get_scraper_for_url(hit_url, category)
                if not scraper:
                    return None
                try:
                    listing = await asyncio.wait_for(scraper.scrape_product(hit_url), timeout=50)
                except Exception as e:
                    logger.debug("Web discovery enrich failed %s: %s", hit_url, e)
                    listing = None
                finally:
                    try:
                        await scraper.close()
                    except Exception:
                        pass
                if listing and listing.name:
                    listing.metadata["source"] = "web_discovery"
                    listing.metadata["discovery_query"] = query
                    listing.metadata["search_snapshot"] = not (
                        listing.description or listing.ingredients or listing.images
                    )
                    return listing
                title = hit.get("title") or ""
                if len(title) < 10:
                    return None
                return ProductListing(
                    name=title,
                    price=0.0,
                    platform=hit.get("platform", "unknown"),
                    category=category,
                    url=hit_url,
                    description=hit.get("snippet", ""),
                    metadata={
                        "source": "web_discovery",
                        "search_snapshot": True,
                        "discovery_query": query,
                    },
                )

        results = await asyncio.gather(*[enrich_one(h) for h in hits[:limit]])
        for item in results:
            if item:
                enriched.append(item)

        if not enriched:
            enriched = await asyncio.to_thread(discover_listings, query, limit, category)

        return enriched, {"count": len(enriched), "error": None, "mode": "web_search", "urls_found": len(hits)}

    async def _fetch_official_baseline(
        self,
        brand_id: str,
        query: str,
        reference: ProductListing,
        category: str,
        limit: int = 5,
    ) -> tuple[ProductListing | None, dict]:
        """Scrape brand official store — authentic source of truth."""
        scraper = get_brand_scraper(brand_id)
        stat_key = f"official_{brand_id}"
        if not scraper:
            return None, {"count": 0, "error": None}

        brand_name = scraper.brand_name
        base_url = getattr(scraper, "base_url", "") or ""
        if not base_url:
            from config.config_loader import get_brand
            brand_cfg = get_brand(brand_id)
            base_url = (brand_cfg or {}).get("official_url", "")

        try:
            results = await asyncio.wait_for(scraper.search(query, limit=limit), timeout=90)
        except Exception as e:
            logger.warning("Official brand search failed %s: %s", brand_id, e)
            try:
                await scraper.close()
            except Exception:
                pass
            results = []

        try:
            await scraper.close()
        except Exception:
            pass

        catalog_results: list[ProductListing] = []
        if base_url:
            try:
                from scrapers.brand_http import search_shopify_catalog

                catalog_results = await asyncio.to_thread(
                    search_shopify_catalog,
                    base_url,
                    reference,
                    brand_name,
                    scraper.platform_id,
                    category,
                    limit,
                )
            except Exception as e:
                logger.debug("Shopify catalog search failed: %s", e)

        seen_urls: set[str] = set()
        merged: list[ProductListing] = []
        for batch in (catalog_results, results or []):
            for r in batch:
                u = (r.url or "").split("?")[0]
                if u and u not in seen_urls:
                    seen_urls.add(u)
                    merged.append(r)

        if not merged:
            return None, {"count": 0, "error": None}

        sem = asyncio.Semaphore(3)

        async def enrich_candidate(r: ProductListing) -> ProductListing | None:
            async with sem:
                detailed = await self._scrape_official_product(brand_id, r.url, reference, category)
                return detailed or r

        enriched = [e for e in await asyncio.gather(*[enrich_candidate(r) for r in merged[:limit * 2]]) if e]
        pool = enriched or merged

        relevant = filter_relevant_listings(pool, reference)
        best = pick_best_official_candidate(relevant or pool, reference)
        if not best:
            return None, {"count": len(pool), "error": None}

        best.is_official = True
        best.metadata["is_brand_official"] = True
        best.metadata["source"] = best.metadata.get("source", "brand_official")
        best.brand = best.brand or brand_name
        best.category = category

        return enrich_listing_pack_size(best, best.url), {
            "count": 1,
            "error": None,
            "url": best.url,
            "stat_key": stat_key,
            "candidates_scanned": len(pool),
        }

    @staticmethod
    async def _noop_official() -> tuple[None, dict]:
        return None, {"count": 0, "error": None}

    async def _boost_meesho(
        self, query: str, category: str, limit: int
    ) -> list[ProductListing]:
        """Extra Meesho discovery when direct search returns nothing."""
        from scrapers.web_discovery import discover_product_urls

        hits = await asyncio.to_thread(
            discover_product_urls, f"{query} site:meesho.com", limit
        )
        meesho_hits = [h for h in hits if h.get("platform") == "meesho"]
        if not meesho_hits:
            return []

        sem = asyncio.Semaphore(2)
        out: list[ProductListing] = []

        async def one(hit: dict) -> None:
            async with sem:
                scraper, _ = get_scraper_for_url(hit["url"], category)
                listing = None
                if scraper:
                    try:
                        listing = await asyncio.wait_for(
                            scraper.scrape_product(hit["url"]), timeout=45
                        )
                    except Exception:
                        listing = None
                    finally:
                        try:
                            await scraper.close()
                        except Exception:
                            pass
                if not listing or not listing.name:
                    listing = ProductListing(
                        name=hit.get("title", ""),
                        price=0.0,
                        platform="meesho",
                        category=category,
                        url=hit["url"],
                        metadata={"source": "web_discovery", "search_snapshot": True},
                    )
                listing.metadata.setdefault("source", "meesho_web_boost")
                out.append(listing)

        await asyncio.gather(*[one(h) for h in meesho_hits[:limit]])
        return out

    async def run(
        self,
        url: str,
        platforms: list[str] | None = None,
        limit_per_source: int = 8,
    ) -> dict[str, Any]:
        if not is_valid_product_url(url):
            return {
                "error": (
                    "Invalid product URL. Paste any product link — Amazon, Flipkart, Nykaa, "
                    "Meesho, Zepto, Blinkit, or a brand official site."
                ),
            }

        init_db()
        parsed = parse_product_url(url)
        source_platform = parsed.get("platform_id", "").replace("official_", "")

        # Preliminary scope from URL host; refined after reference scrape
        scope = resolve_search_scope("", category=None, brand=parsed.get("brand_id"))
        reference, parsed, ref_error = await self._scrape_reference(url, scope["category"])
        if not reference:
            reference = self._reference_from_url_slug(url, parsed)
            if reference:
                ref_error = None
                reference.metadata["partial_reference"] = True
                reference.metadata["reference_url"] = url
                reference.metadata["scrape_note"] = (
                    "Auto-scrape was blocked or product unavailable. "
                    "Using product name from URL — prices from other platforms will still be compared."
                )
        if ref_error or not reference:
            return {
                "error": ref_error or "Failed to scrape reference product. Try a brand official site URL or Amazon link.",
                "parsed_url": parsed,
            }

        if not reference.metadata.get("pack_size_value"):
            try:
                reference = await asyncio.to_thread(
                    enrich_from_product_page, reference, url, scope["category"]
                )
            except Exception as e:
                logger.debug("Reference enrich after scrape failed: %s", e)

        query = optimize_search_query(reference.name, reference.brand or "")
        if not query or len(query) < 8:
            from pipeline.product_variant import build_product_search_query
            query = build_product_search_query(reference.name, reference.brand or "")
        brand_id = parsed.get("brand_id") or detect_brand(reference.name)
        scope = resolve_search_scope(query, category=None, brand=brand_id, platforms=platforms)
        reference.category = scope["category"]
        reference.brand = reference.brand or scope.get("brand_display") or extract_brand_display_name(brand_id, reference.name)
        if reference.price <= 0 or reference.metadata.get("source") in ("url_slug", "nykaa_html"):
            reference.metadata["partial_reference"] = True
            reference.metadata.setdefault(
                "scrape_note",
                "Reference price could not be loaded from the link (site may block bots). "
                "Comparisons use product name matching — prices on other platforms are still analyzed.",
            )

        scrape_stats: dict[str, dict] = {"reference": {"count": 1, "error": None, "url": url}}

        # ── Step 2: Brand official site (source of truth) — before any marketplace search ──
        official_baseline, official_stat = (
            await self._fetch_official_baseline(brand_id, query, reference, scope["category"], limit_per_source)
            if brand_id
            else await self._noop_official()
        )
        if brand_id and official_stat.get("stat_key"):
            scrape_stats[official_stat["stat_key"]] = official_stat
        elif brand_id:
            scrape_stats[f"official_{brand_id}"] = official_stat

        compare_baseline = official_baseline or reference
        baseline = compare_baseline
        ref_auth_id = hashlib.sha256(f"ref:{baseline.url}".encode()).hexdigest()[:32]
        auth_dict = {
            "id": ref_auth_id,
            "brand_id": brand_id or "unknown",
            "name": baseline.name,
            "category": baseline.category,
            "price": baseline.price,
            "mrp": baseline.mrp,
            "description": baseline.description,
            "ingredients": baseline.ingredients,
            "images": baseline.images,
            "authorised_sellers": [baseline.seller_name] if baseline.seller_name else [],
        }
        self.indexer.index_product(auth_dict)
        authentic_dicts = [auth_dict]
        brand_display = scope.get("brand_display") or reference.brand

        # ── Step 3: Verify pasted link vs brand official (is YOUR link fake?) ──
        is_pasted_official = parsed.get("source_type") == "brand_official"
        ref_match = self.matcher.match_listing(reference, authentic_dicts)
        if is_pasted_official:
            ref_risk = FakeRiskResult(0.0, "Low", [], [])
            link_verdict = classify_pasted_link(
                reference, official_baseline, ref_risk, ref_match, source_platform=source_platform
            )
        else:
            ref_risk = self.scorer.score(
                reference,
                authentic=auth_dict,
                brand_name=brand_display,
                brand_id=brand_id,
                category=scope["category"],
                peer_median_price=compare_baseline.price or None,
                reference_listing=compare_baseline,
            )
            link_verdict = classify_pasted_link(
                reference, official_baseline, ref_risk, ref_match, source_platform=source_platform
            )

        # ── Step 4: Cross-platform search (only after link verification) ──
        compare_platforms = [p for p in scope["platforms"] if p != source_platform]
        if not compare_platforms:
            compare_platforms = scope["platforms"]

        scrapers = get_scrapers_for_scope(compare_platforms, [], scope["category"])
        platform_tasks = [
            self._scrape_platform(s, query, limit_per_source) for s in scrapers["platforms"]
        ]
        platform_batches, (discovery_listings, discovery_stat), meesho_extra = await asyncio.gather(
            asyncio.gather(*platform_tasks),
            self._discover_via_web(query, scope["category"], limit_per_source),
            self._boost_meesho(query, scope["category"], max(limit_per_source, 12)),
        )
        scrape_stats["web_discovery"] = discovery_stat

        listings: list[ProductListing] = []
        meesho_direct = 0
        for source, batch, error in platform_batches:
            scrape_stats[source] = {"count": len(batch), "error": error}
            if source == "meesho":
                meesho_direct = len(batch)
            listings.extend(batch)
        listings.extend(discovery_listings)
        if meesho_extra:
            listings.extend(meesho_extra)

        scrape_stats["meesho"] = {
            "count": meesho_direct + len(meesho_extra or []),
            "error": None,
            "via": "mandatory_scan",
            "direct": meesho_direct,
            "web_boost": len(meesho_extra or []),
        }

        listings = deduplicate_listings(listings)

        enrich_sem = asyncio.Semaphore(4)

        async def enrich_marketplace(l: ProductListing) -> ProductListing:
            async with enrich_sem:
                return await self._enrich_listing_from_page(l, scope["category"])

        listings = list(await asyncio.gather(*[enrich_marketplace(l) for l in listings]))

        target_pack = reference_pack_label(reference)
        relevant = filter_relevant_listings(listings, reference)
        for listing in relevant:
            listing.metadata["compare_reference_name"] = reference.name

        if compare_baseline.price <= 0 and relevant:
            import statistics
            prices = sorted(l.price for l in relevant if l.price and l.price >= 99)
            if prices:
                compare_baseline.price = statistics.median(prices)
                compare_baseline.mrp = compare_baseline.mrp or compare_baseline.price
                if official_baseline:
                    official_baseline.price = compare_baseline.price
                    official_baseline.mrp = compare_baseline.mrp
                auth_dict["price"] = compare_baseline.price
                auth_dict["mrp"] = compare_baseline.mrp
                if reference.price <= 0:
                    reference.price = compare_baseline.price
                    reference.mrp = reference.mrp or reference.price
                reference.metadata.setdefault(
                    "scrape_note",
                    "Could not load official/reference price — using median marketplace price "
                    f"₹{compare_baseline.price:.0f} for comparison.",
                )
                reference.metadata["reference_price_inferred"] = True

        all_platforms = set(compare_platforms) | {source_platform}
        for pid in all_platforms:
            if not pid:
                continue
            cnt = sum(1 for l in relevant if l.platform == pid)
            if cnt > 0:
                scrape_stats[pid] = {"count": cnt, "error": None}

        search_id = self._search_id(url)
        search_results: list[dict] = []

        with get_db() as db:
            crud.save_authentic_product(db, brand_id or "reference", baseline)

            # Save reference + link verdict
            reference.metadata["is_reference"] = True
            ref_saved = crud.save_listing(db, reference, search_id, ref_auth_id)
            crud.save_risk_score(db, ref_saved.id, ref_risk)
            ref_result = SearchResult(reference, ref_match, ref_risk, None).to_dict()
            ref_result["listing_id"] = ref_saved.id
            ref_result["authenticity"] = {
                "authenticity_label": "reference",
                "authenticity_display": "Your Pasted Link",
                "authenticity_reason": link_verdict.get("authenticity_reason", ""),
                "is_likely_sale": link_verdict.get("is_likely_sale", False),
                "price_vs_reference_pct": link_verdict.get("price_vs_reference_pct", 0.0),
                "pack_size": link_verdict.get("pack_size"),
            }
            search_results.append(ref_result)

            if official_baseline and official_baseline.url != reference.url:
                official_baseline.metadata["is_brand_official"] = True
                off_match = self.matcher.match_listing(official_baseline, authentic_dicts)
                off_risk = FakeRiskResult(0.0, "Low", [], [])
                off_class = classify_listing(official_baseline, compare_baseline, off_risk, off_match)
                off_saved = crud.save_listing(db, official_baseline, search_id, ref_auth_id)
                crud.save_risk_score(db, off_saved.id, off_risk)
                off_result = SearchResult(official_baseline, off_match, off_risk, None).to_dict()
                off_result["listing_id"] = off_saved.id
                off_result["authenticity"] = off_class
                search_results.append(off_result)

            for listing in relevant:
                match = self.matcher.match_listing(listing, authentic_dicts)
                risk = self.scorer.score(
                    listing,
                    authentic=auth_dict,
                    brand_name=brand_display,
                    brand_id=brand_id,
                    category=scope["category"],
                    peer_median_price=compare_baseline.price,
                    reference_listing=compare_baseline,
                )
                classification = classify_listing(
                    listing, compare_baseline, risk, match, is_reference=False
                )
                if classification["authenticity_label"] == "likely_authentic_sale":
                    risk.overall_score = max(0, risk.overall_score - 25)
                    if risk.overall_score <= 25:
                        risk.risk_label = "Low"

                verdict = None
                if (
                    risk.overall_score >= self.scorer.settings.llm_min_risk_for_verdict
                    or classification["authenticity_label"] in (
                        "likely_fake", "suspicious", "likely_authentic_sale"
                    )
                ):
                    verdict = self.llm.analyze_url_comparison(
                        listing, compare_baseline, risk, classification, auth_dict
                    )

                auth_id = match.matched_authentic_id if match else None
                saved = crud.save_listing(db, listing, search_id, auth_id)
                crud.save_risk_score(db, saved.id, risk)
                if verdict:
                    crud.save_verdict(db, saved.id, verdict)

                sr = SearchResult(listing, match, risk, verdict)
                result_dict = sr.to_dict()
                result_dict["listing_id"] = saved.id
                result_dict["authenticity"] = classification
                search_results.append(result_dict)

            crud.save_search_cache(db, query, scope["category"], compare_platforms, len(search_results))

        legit_products, fake_products = split_marketplace_results(search_results)

        pack_msg = None
        if target_pack and not legit_products and not fake_products:
            pack_msg = (
                f"The {target_pack} pack (same as your link) was not found on other platforms in this scan. "
                "Try again later or check the brand official site."
            )
        elif target_pack:
            pack_msg = f"Showing only the {target_pack} pack — same size as your link."
        elif not reference.metadata.get("pack_size_value"):
            pack_msg = (
                "Pack size could not be read from your link — other platforms are matched by product name only."
            )

        return {
            "mode": "url_analysis",
            "reference_url": url,
            "reference_product": reference.to_dict(),
            "official_baseline": official_baseline.to_dict() if official_baseline else None,
            "link_verdict": link_verdict,
            "target_pack_size": target_pack,
            "pack_size_note": pack_msg,
            "brand_id": brand_id,
            "brand_display": brand_display,
            "partial_reference": bool(reference.metadata.get("partial_reference")),
            "reference_note": reference.metadata.get("scrape_note"),
            "search_query": query,
            "scope": scope,
            "result_count": len(search_results),
            "legit_products": legit_products,
            "fake_products": fake_products,
            "results": search_results,
            "summary": self._build_summary(search_results, link_verdict),
            "message": pack_msg if pack_msg and not legit_products and not fake_products else (
                None if legit_products or fake_products else (
                    "No matching listings found on other platforms — your link was still checked against the brand site."
                )
            ),
        }

    @staticmethod
    def _build_summary(results: list[dict], link_verdict: dict | None = None) -> dict:
        counts: dict[str, int] = {}
        for r in results:
            label = r.get("authenticity", {}).get("authenticity_label", "unknown")
            counts[label] = counts.get(label, 0) + 1
        legit = counts.get("likely_authentic", 0) + counts.get("likely_authentic_sale", 0)
        return {
            "total": len(results),
            "by_label": counts,
            "likely_fake": counts.get("likely_fake", 0),
            "likely_authentic": legit,
            "on_sale": counts.get("likely_authentic_sale", 0),
            "suspicious": counts.get("suspicious", 0),
            "link_verdict": (link_verdict or {}).get("authenticity_label"),
            "link_verdict_display": (link_verdict or {}).get("authenticity_display"),
        }
