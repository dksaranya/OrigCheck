"""Prevent duplicate listings in the database."""

from __future__ import annotations

import hashlib

from origcheck.types import ProductListing


def listing_fingerprint(listing: ProductListing) -> str:
    raw = f"{listing.platform}:{listing.product_id or listing.url}:{listing.name[:100]}"
    return hashlib.sha256(raw.encode()).hexdigest()


def deduplicate_listings(listings: list[ProductListing]) -> list[ProductListing]:
    seen: set[str] = set()
    unique: list[ProductListing] = []
    for listing in listings:
        fp = listing_fingerprint(listing)
        if fp not in seen:
            seen.add(fp)
            unique.append(listing)
    return unique
