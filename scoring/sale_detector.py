"""Detect legitimate sales vs suspicious deep discounts."""

from __future__ import annotations

import re

from pipeline.product_variant import comparable_unit_prices, price_compare_pct
from origcheck.types import ProductListing

SALE_KEYWORDS = re.compile(
    r"\b(sale|offer|deal|discount|clearance|festive|festival|prime\s*day|"
    r"big\s*billion|great\s*indian|flash|limited\s*time|special\s*price|"
    r"bank\s*offer|coupon|promo|markdown|reduced)\b",
    re.I,
)

OFFICIAL_SELLER_KEYWORDS = re.compile(
    r"\b(official|brand\s*store|authorised|authorized|direct|flagship)\b",
    re.I,
)


class SaleDetector:
    def detect(
        self,
        listing: ProductListing,
        reference_price: float,
        reference_mrp: float | None,
        reference_name: str = "",
        reference_listing: ProductListing | None = None,
    ) -> tuple[bool, float, list[str], str]:
        """
        Returns: is_likely_sale, confidence 0-1, flags, reason
        """
        flags: list[str] = []
        ref_mrp = reference_mrp or reference_price
        if reference_price <= 0:
            return False, 0.0, [], ""

        ref_name = reference_name or listing.metadata.get("compare_reference_name", "")
        discount_pct, mode = price_compare_pct(
            listing.price, listing.name, reference_price, ref_name,
            listing=listing, reference=reference_listing,
        ) if ref_name or reference_listing else (0.0, "absolute")
        if not ref_name and reference_price > 0:
            discount_pct = ((reference_price - listing.price) / reference_price) * 100

        if mode == "per_unit":
            flags.append("compared_per_unit_price")
        if discount_pct <= 5:
            return False, 0.0, [], "Price matches reference"

        if discount_pct > 55:
            return False, 0.0, ["discount_too_steep_for_sale"], "Discount too deep for a typical sale"

        score = 0.0

        # MRP strikethrough on listing aligns with reference
        if listing.mrp and ref_mrp > 0:
            mrp_diff = abs(listing.mrp - ref_mrp) / ref_mrp
            if mrp_diff < 0.08:
                flags.append("mrp_matches_reference")
                score += 0.25
            if listing.price < listing.mrp:
                flags.append("listing_shows_discount_from_mrp")
                score += 0.2

        text_blob = f"{listing.name} {listing.description} {listing.seller_name or ''}"
        if SALE_KEYWORDS.search(text_blob):
            flags.append("sale_keywords_present")
            score += 0.2

        if listing.seller_name and OFFICIAL_SELLER_KEYWORDS.search(listing.seller_name):
            flags.append("official_or_brand_seller")
            score += 0.25

        if listing.metadata.get("on_sale") or listing.metadata.get("deal_badge"):
            flags.append("platform_sale_badge")
            score += 0.2

        # Typical retail sale band: 10–45% off
        if 10 <= discount_pct <= 45:
            flags.append(f"discount_{discount_pct:.0f}pct_in_sale_range")
            score += 0.15
        elif discount_pct > 45:
            score -= 0.1

        is_sale = score >= 0.45 and discount_pct >= 8
        reason = ""
        if is_sale:
            reason = (
                f"Price is {discount_pct:.0f}% below your reference listing, but sale indicators "
                f"({', '.join(flags[:3])}) suggest a legitimate offer rather than a counterfeit."
            )
        elif discount_pct >= 15 and score >= 0.25:
            reason = f"Moderate discount ({discount_pct:.0f}%) — some sale signals but not conclusive."

        return is_sale, min(1.0, score), flags, reason
