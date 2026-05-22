"""Name manipulation scoring."""

from __future__ import annotations

from config.settings import get_settings
from matching.name_fuzzy_matcher import NameFuzzyMatcher
from origcheck.types import ProductListing, SignalScore


class NameAnalyzer:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.matcher = NameFuzzyMatcher(self.settings.name_edit_distance_typo_max)

    def analyze(self, listing: ProductListing, brand_name: str) -> SignalScore:
        score, flags = self.matcher.score_name_manipulation(listing.name, brand_name)
        if not self.matcher.brand_in_name(listing.name, brand_name) and brand_name:
            flags.append("brand_not_in_title")
            score = min(100.0, score + 30.0)
        return SignalScore(
            "name_manipulation",
            score,
            self.settings.weight_name,
            flags,
            {"listing_name": listing.name, "expected_brand": brand_name},
        )
