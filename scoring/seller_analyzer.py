"""Seller trust analysis."""

from __future__ import annotations

from config.settings import get_settings
from scoring.listing_context import is_search_snapshot, is_trusted_marketplace
from origcheck.types import ProductListing, SignalScore


class SellerAnalyzer:
    def __init__(self) -> None:
        self.settings = get_settings()

    def analyze(self, listing: ProductListing, authorised_sellers: list[str] | None = None) -> SignalScore:
        flags = []
        score = 0.0
        details = {
            "seller_name": listing.seller_name,
            "seller_rating": listing.seller_rating,
            "review_count": listing.review_count,
        }

        if listing.is_official:
            return SignalScore("seller_trust", 0.0, self.settings.weight_seller, [], details)

        seller_lower = (listing.seller_name or "").lower()
        if authorised_sellers:
            for auth in authorised_sellers:
                if auth.lower() in seller_lower or seller_lower in auth.lower():
                    return SignalScore("seller_trust", 0.0, self.settings.weight_seller, ["authorised_seller"], details)

        if "official" in seller_lower or "brand store" in seller_lower:
            return SignalScore("seller_trust", 5.0, self.settings.weight_seller, ["claims_official"], details)

        rating = listing.seller_rating
        reviews = listing.review_count or 0

        if rating is not None and rating < 3.5:
            flags.append("low_seller_rating")
            score += 30.0
        if reviews < 100:
            if not (is_search_snapshot(listing) and is_trusted_marketplace(listing)):
                flags.append("low_review_count")
                score += 20.0
        if not listing.seller_name:
            if is_trusted_marketplace(listing) and is_search_snapshot(listing):
                flags.append("seller_not_loaded")
                score += 8.0
            else:
                flags.append("unknown_seller")
                score += 25.0

        if is_search_snapshot(listing):
            score = min(score, 30.0)

        return SignalScore("seller_trust", min(100.0, score), self.settings.weight_seller, flags, details)
