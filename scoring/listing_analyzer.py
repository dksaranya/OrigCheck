"""Listing completeness analysis."""

from __future__ import annotations

from config.settings import get_settings
from scoring.listing_context import is_search_snapshot, is_trusted_marketplace
from origcheck.types import ProductListing, SignalScore


class ListingAnalyzer:
    def __init__(self) -> None:
        self.settings = get_settings()

    def analyze(self, listing: ProductListing, category: str) -> SignalScore:
        flags = []
        score = 0.0
        details = {}
        snapshot = is_search_snapshot(listing)

        if not listing.description or len(listing.description) < 50:
            if not snapshot:
                flags.append("thin_description")
                score += 20.0
            elif len(listing.description or "") < 10:
                flags.append("thin_description")
                score += 8.0
        details["description_length"] = len(listing.description or "")

        if category == "beauty" and not listing.ingredients:
            if not snapshot:
                flags.append("missing_ingredients")
                score += 35.0
            else:
                flags.append("ingredients_not_loaded")
                score += 5.0

        if not listing.images:
            if not snapshot:
                flags.append("no_images")
                score += 30.0
            else:
                score += 5.0
        elif len(listing.images) == 1:
            flags.append("single_image_only")
            score += 10.0 if not snapshot else 3.0

        stock_photo_indicators = ["placeholder", "stock", "default", "no-image"]
        if listing.images and any(ind in listing.images[0].lower() for ind in stock_photo_indicators):
            flags.append("possible_stock_photo")
            score += 15.0

        if not listing.mrp and category in ("beauty", "electronics"):
            if not snapshot:
                flags.append("missing_mrp")
                score += 15.0
            else:
                score += 5.0

        if snapshot:
            score = min(score, 25.0)

        return SignalScore("listing_completeness", min(100.0, score), self.settings.weight_listing, flags, details)
