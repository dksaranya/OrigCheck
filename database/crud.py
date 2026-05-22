"""Database CRUD operations."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from database.models import (
    AuthenticProduct,
    Listing,
    PriceSnapshot,
    RiskScore,
    SearchCache,
    Verdict,
)
from origcheck.types import FakeRiskResult, LLMVerdict, ProductListing, SignalScore


def _listing_id(platform: str, product_id: str, url: str) -> str:
    raw = f"{platform}:{product_id or url}"
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


def _search_id(query: str, category: str) -> str:
    raw = f"{query.lower().strip()}:{category}"
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


def save_authentic_product(db: Session, brand_id: str, listing: ProductListing) -> AuthenticProduct:
    product_id = hashlib.sha256(f"{brand_id}:{listing.name}".encode()).hexdigest()[:32]
    existing = db.query(AuthenticProduct).filter(AuthenticProduct.id == product_id).first()
    if existing:
        existing.name = listing.name
        existing.price = listing.price
        existing.mrp = listing.mrp or listing.price
        existing.description = listing.description
        existing.ingredients = listing.ingredients
        existing.images = listing.images
        existing.updated_at = datetime.utcnow()
        return existing

    product = AuthenticProduct(
        id=product_id,
        brand_id=brand_id,
        name=listing.name,
        category=listing.category,
        subcategory=listing.subcategory,
        official_url=listing.url,
        price=listing.price,
        mrp=listing.mrp or listing.price,
        description=listing.description,
        ingredients=listing.ingredients,
        images=listing.images,
    )
    db.add(product)
    return product


def save_listing(
    db: Session,
    listing: ProductListing,
    search_id: str,
    authentic_product_id: str | None = None,
) -> Listing:
    lid = _listing_id(listing.platform, listing.product_id, listing.url)
    existing = db.query(Listing).filter(Listing.id == lid).first()
    if existing:
        existing.price = listing.price
        existing.mrp = listing.mrp
        existing.seller_rating = listing.seller_rating
        existing.review_count = listing.review_count
        existing.scraped_at = datetime.utcnow()
        existing.authentic_product_id = authentic_product_id or existing.authentic_product_id
        db.add(PriceSnapshot(listing_id=lid, price=listing.price, mrp=listing.mrp))
        return existing

    row = Listing(
        id=lid,
        search_id=search_id,
        platform=listing.platform,
        product_id=listing.product_id,
        name=listing.name,
        price=listing.price,
        mrp=listing.mrp,
        url=listing.url,
        seller_name=listing.seller_name,
        seller_rating=listing.seller_rating,
        review_count=listing.review_count,
        description=listing.description,
        ingredients=listing.ingredients,
        images=listing.images,
        brand=listing.brand,
        category=listing.category,
        is_official=listing.is_official,
        authentic_product_id=authentic_product_id,
        raw_metadata=listing.metadata,
    )
    db.add(row)
    db.add(PriceSnapshot(listing_id=lid, price=listing.price, mrp=listing.mrp))
    return row


def save_risk_score(db: Session, listing_id: str, risk: FakeRiskResult) -> RiskScore:
    existing = db.query(RiskScore).filter(RiskScore.listing_id == listing_id).first()
    signal_map = {s.signal_name: s for s in risk.signals}
    data = {
        "listing_id": listing_id,
        "overall_score": risk.overall_score,
        "risk_label": risk.risk_label,
        "price_score": signal_map.get("price_deviation", SignalScore("price_deviation", 0, 0)).score,
        "seller_score": signal_map.get("seller_trust", SignalScore("seller_trust", 0, 0)).score,
        "name_score": signal_map.get("name_manipulation", SignalScore("name_manipulation", 0, 0)).score,
        "listing_score": signal_map.get("listing_completeness", SignalScore("listing_completeness", 0, 0)).score,
        "review_score": signal_map.get("review_authenticity", SignalScore("review_authenticity", 0, 0)).score,
        "triggered_flags": risk.triggered_flags,
        "signal_details": {s.signal_name: {"flags": s.flags, "details": s.details} for s in risk.signals},
    }
    if existing:
        for k, v in data.items():
            setattr(existing, k, v)
        existing.computed_at = datetime.utcnow()
        return existing
    row = RiskScore(**data)
    db.add(row)
    return row


def save_verdict(db: Session, listing_id: str, verdict: LLMVerdict, cache_hours: int = 24) -> Verdict:
    existing = db.query(Verdict).filter(Verdict.listing_id == listing_id).first()
    expires = datetime.utcnow() + timedelta(hours=cache_hours)
    if existing and existing.expires_at and existing.expires_at > datetime.utcnow():
        return existing
    if existing:
        existing.verdict_text = verdict.verdict_text
        existing.verdict_label = verdict.verdict_label
        existing.confidence = verdict.confidence
        existing.evidence_points = verdict.evidence_points
        existing.recommended_action = verdict.recommended_action
        existing.structured = verdict.structured
        existing.expires_at = expires
        return existing
    row = Verdict(
        listing_id=listing_id,
        verdict_text=verdict.verdict_text,
        verdict_label=verdict.verdict_label,
        confidence=verdict.confidence,
        evidence_points=verdict.evidence_points,
        recommended_action=verdict.recommended_action,
        structured=verdict.structured,
        expires_at=expires,
    )
    db.add(row)
    return row


def get_cached_search(db: Session, query: str, category: str, max_age_hours: int = 6) -> SearchCache | None:
    sid = _search_id(query, category)
    cache = db.query(SearchCache).filter(SearchCache.id == sid).first()
    if cache and cache.expires_at and cache.expires_at > datetime.utcnow():
        return cache
    if cache and (datetime.utcnow() - cache.created_at) < timedelta(hours=max_age_hours):
        return cache
    return None


def save_search_cache(db: Session, query: str, category: str, platforms: list[str], result_count: int) -> SearchCache:
    sid = _search_id(query, category)
    cache = SearchCache(
        id=sid,
        query=query,
        category=category,
        platforms=platforms,
        result_count=result_count,
        expires_at=datetime.utcnow() + timedelta(hours=6),
    )
    db.merge(cache)
    return cache


def get_listings_for_search(db: Session, query: str, category: str) -> list[Listing]:
    sid = _search_id(query, category)
    return db.query(Listing).filter(Listing.search_id == sid).all()


def get_listing_with_report(db: Session, listing_id: str) -> dict[str, Any] | None:
    listing = db.query(Listing).filter(Listing.id == listing_id).first()
    if not listing:
        return None
    return {
        "listing": listing,
        "risk": listing.risk_score,
        "verdict": listing.verdict,
        "authentic": listing.authentic_product,
        "price_history": listing.price_history,
    }


def get_flagged_listings_for_brand(db: Session, brand_id: str, min_risk: float = 50) -> list[Listing]:
    return (
        db.query(Listing)
        .join(RiskScore)
        .filter(Listing.brand.ilike(f"%{brand_id}%"))
        .filter(RiskScore.overall_score >= min_risk)
        .order_by(RiskScore.overall_score.desc())
        .all()
    )


def get_authentic_products_by_category(db: Session, category: str) -> list[AuthenticProduct]:
    return db.query(AuthenticProduct).filter(AuthenticProduct.category == category).all()
