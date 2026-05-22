"""Cross-listing price baseline when no authentic product is available."""

from __future__ import annotations

import statistics

from origcheck.types import ProductListing


def median_listing_price(listings: list[ProductListing], exclude_official: bool = True) -> float | None:
    prices = [
        l.price for l in listings
        if l.price > 0 and (not exclude_official or not l.is_official)
    ]
    if len(prices) < 2:
        return prices[0] if prices else None
    return statistics.median(prices)


def build_peer_authentic_proxy(listings: list[ProductListing]) -> dict | None:
    """Use the highest-quality listing cluster as a peer reference."""
    official = [l for l in listings if l.is_official]
    if official:
        best = max(official, key=lambda x: len(x.description or "") + len(x.ingredients or ""))
        return {
            "id": "peer_official",
            "name": best.name,
            "price": best.price,
            "mrp": best.mrp or best.price,
            "description": best.description,
            "ingredients": best.ingredients,
            "images": best.images,
            "authorised_sellers": [],
        }

    non_official = [l for l in listings if not l.is_official and l.price > 0]
    if not non_official:
        return None

    median = median_listing_price(non_official, exclude_official=False)
    if median is None:
        return None

    # Reference = listing closest to median with most complete data
    candidates = sorted(non_official, key=lambda x: abs(x.price - median))
    best = candidates[0]
    return {
        "id": "peer_median",
        "name": best.name,
        "price": median,
        "mrp": best.mrp or median,
        "description": best.description,
        "ingredients": best.ingredients,
        "images": best.images,
        "authorised_sellers": [],
    }


def infer_brand_from_query(query: str) -> str:
    """First significant token as brand hint for unknown products."""
    stopwords = {"the", "a", "an", "for", "with", "and", "or", "new", "original", "buy"}
    for token in query.split():
        clean = token.strip(".,!?()").lower()
        if len(clean) >= 2 and clean not in stopwords:
            return token.strip(".,!?()")
    return query.split()[0] if query.split() else ""
