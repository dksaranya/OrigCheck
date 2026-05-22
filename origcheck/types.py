"""Shared dataclasses used across scrapers, matching, and scoring."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class ProductListing:
    """Standardised output from any scraper — platform or brand official."""

    name: str
    price: float
    currency: str = "INR"
    platform: str = ""
    url: str = ""
    seller_name: str = ""
    seller_rating: float | None = None
    review_count: int | None = None
    description: str = ""
    ingredients: str = ""
    images: list[str] = field(default_factory=list)
    mrp: float | None = None
    brand: str = ""
    category: str = ""
    subcategory: str = ""
    product_id: str = ""
    is_official: bool = False
    scraped_at: datetime = field(default_factory=datetime.utcnow)
    raw_html_snippet: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "price": self.price,
            "currency": self.currency,
            "platform": self.platform,
            "url": self.url,
            "seller_name": self.seller_name,
            "seller_rating": self.seller_rating,
            "review_count": self.review_count,
            "description": self.description,
            "ingredients": self.ingredients,
            "images": self.images,
            "mrp": self.mrp,
            "brand": self.brand,
            "category": self.category,
            "subcategory": self.subcategory,
            "product_id": self.product_id,
            "is_official": self.is_official,
            "scraped_at": self.scraped_at.isoformat(),
            "metadata": self.metadata,
        }


@dataclass
class MatchResult:
    matched_authentic_id: str | None
    matched_authentic_name: str | None
    text_similarity: float
    image_similarity: float | None
    name_edit_distance: int
    combined_confidence: float
    is_likely_match: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "matched_authentic_id": self.matched_authentic_id,
            "matched_authentic_name": self.matched_authentic_name,
            "text_similarity": self.text_similarity,
            "image_similarity": self.image_similarity,
            "name_edit_distance": self.name_edit_distance,
            "combined_confidence": self.combined_confidence,
            "is_likely_match": self.is_likely_match,
        }


@dataclass
class SignalScore:
    signal_name: str
    score: float  # 0-100 risk
    weight: float
    flags: list[str] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class FakeRiskResult:
    overall_score: float
    risk_label: str  # Low, Medium, High, Critical
    signals: list[SignalScore]
    triggered_flags: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "overall_score": self.overall_score,
            "risk_label": self.risk_label,
            "signals": [
                {
                    "signal_name": s.signal_name,
                    "score": s.score,
                    "weight": s.weight,
                    "flags": s.flags,
                    "details": s.details,
                }
                for s in self.signals
            ],
            "triggered_flags": self.triggered_flags,
        }


@dataclass
class LLMVerdict:
    verdict_text: str
    verdict_label: str
    confidence: float
    evidence_points: list[str]
    recommended_action: str
    structured: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "verdict_text": self.verdict_text,
            "verdict_label": self.verdict_label,
            "confidence": self.confidence,
            "evidence_points": self.evidence_points,
            "recommended_action": self.recommended_action,
            "structured": self.structured,
        }


@dataclass
class SearchResult:
    listing: ProductListing
    match: MatchResult | None
    risk: FakeRiskResult | None
    verdict: LLMVerdict | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "listing": self.listing.to_dict(),
            "match": self.match.to_dict() if self.match else None,
            "risk": self.risk.to_dict() if self.risk else None,
            "verdict": self.verdict.to_dict() if self.verdict else None,
        }
