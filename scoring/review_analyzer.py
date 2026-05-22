"""Review pattern authenticity."""

from __future__ import annotations

from config.settings import get_settings
from origcheck.types import ProductListing, SignalScore


class ReviewAnalyzer:
    def __init__(self) -> None:
        self.settings = get_settings()

    def analyze(self, listing: ProductListing, review_metadata: dict | None = None) -> SignalScore:
        flags = []
        score = 0.0
        details = {"review_count": listing.review_count}

        reviews = listing.review_count or 0
        if reviews == 0:
            flags.append("no_reviews")
            score += 15.0
        elif reviews < 5 and listing.seller_rating and listing.seller_rating > 4.5:
            flags.append("high_rating_few_reviews")
            score += 25.0

        if review_metadata:
            burst = review_metadata.get("reviews_same_day", 0)
            if burst >= 10:
                flags.append("review_burst_pattern")
                score += 40.0
                details["reviews_same_day"] = burst

        return SignalScore("review_authenticity", min(100.0, score), self.settings.weight_review, flags, details)
