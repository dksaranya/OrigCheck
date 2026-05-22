"""Orchestrates all 5 scoring modules into a weighted fake risk score."""

from __future__ import annotations

from config.settings import get_settings
from scoring.listing_analyzer import ListingAnalyzer
from scoring.name_analyzer import NameAnalyzer
from scoring.price_analyzer import PriceAnalyzer
from scoring.review_analyzer import ReviewAnalyzer
from scoring.seller_analyzer import SellerAnalyzer
from origcheck.types import FakeRiskResult, ProductListing, SignalScore


class FakeScorer:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.price_analyzer = PriceAnalyzer()
        self.seller_analyzer = SellerAnalyzer()
        self.name_analyzer = NameAnalyzer()
        self.listing_analyzer = ListingAnalyzer()
        self.review_analyzer = ReviewAnalyzer()

    def _risk_label(self, score: float) -> str:
        if score <= self.settings.risk_low_max:
            return "Low"
        if score <= self.settings.risk_medium_max:
            return "Medium"
        if score <= self.settings.risk_high_max:
            return "High"
        return "Critical"

    def score(
        self,
        listing: ProductListing,
        authentic: dict | None = None,
        brand_name: str = "",
        brand_id: str | None = None,
        category: str = "",
        peer_median_price: float | None = None,
        reference_listing: ProductListing | None = None,
    ) -> FakeRiskResult:
        if listing.is_official:
            return FakeRiskResult(0.0, "Low", [], [])

        auth_price = authentic.get("price") if authentic else None
        auth_mrp = authentic.get("mrp") if authentic else None
        auth_sellers = authentic.get("authorised_sellers", []) if authentic else []
        ref_name = (authentic.get("name") if authentic else "") or ""

        signals: list[SignalScore] = [
            self.price_analyzer.analyze(
                listing,
                auth_price,
                auth_mrp,
                brand_id,
                peer_median_price,
                reference_name=ref_name,
                reference_listing=reference_listing,
            ),
            self.seller_analyzer.analyze(listing, auth_sellers),
            self.name_analyzer.analyze(listing, brand_name or listing.brand),
            self.listing_analyzer.analyze(listing, category or listing.category),
            self.review_analyzer.analyze(listing),
        ]

        overall = sum(s.score * s.weight for s in signals)
        flags = []
        for s in signals:
            flags.extend(s.flags)

        return FakeRiskResult(
            overall_score=round(overall, 2),
            risk_label=self._risk_label(overall),
            signals=signals,
            triggered_flags=flags,
        )
