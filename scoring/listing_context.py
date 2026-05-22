"""Helpers for scoring listings at different data completeness levels."""

from __future__ import annotations

from origcheck.types import ProductListing

TRUSTED_MARKETPLACES = frozenset({
    "amazon", "flipkart", "nykaa", "meesho", "tatacliq", "jiomart", "myntra", "snapdeal",
})


def is_search_snapshot(listing: ProductListing) -> bool:
    if listing.metadata.get("search_snapshot"):
        return True
    return listing.metadata.get("source") in ("http_search", "web_discovery")


def is_trusted_marketplace(listing: ProductListing) -> bool:
    return listing.platform in TRUSTED_MARKETPLACES
