"""Combines text, image, and fuzzy name matchers."""

from __future__ import annotations

from matching.image_matcher import ImageMatcher
from matching.name_fuzzy_matcher import NameFuzzyMatcher
from matching.product_matcher import ProductMatcher
from origcheck.types import MatchResult, ProductListing


class MatchAggregator:
    def __init__(self) -> None:
        self.text_matcher = ProductMatcher()
        self.image_matcher = ImageMatcher()
        self.name_matcher = NameFuzzyMatcher()

    def match_listing(
        self,
        listing: ProductListing,
        authentic_products: list[dict],
    ) -> MatchResult:
        text_result = self.text_matcher.match(listing, authentic_products)

        if text_result.matched_authentic_id:
            auth = next(
                (a for a in authentic_products if a["id"] == text_result.matched_authentic_id),
                None,
            )
            if auth and listing.images and auth.get("images"):
                img_sim = self.image_matcher.compare(listing, auth["images"])
                text_result.image_similarity = img_sim

        # Boost combined confidence with image signal
        combined = text_result.text_similarity
        if text_result.image_similarity is not None:
            combined = 0.6 * text_result.text_similarity + 0.4 * text_result.image_similarity
        text_result.combined_confidence = combined
        text_result.is_likely_match = combined >= 0.75

        return text_result
