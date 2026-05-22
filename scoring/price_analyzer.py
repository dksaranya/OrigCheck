"""Price deviation from authentic MRP range."""

from __future__ import annotations

from config.config_loader import get_brand
from config.settings import get_settings
from pipeline.product_variant import comparable_unit_prices, parse_listing_variant, price_compare_pct
from origcheck.types import ProductListing, SignalScore


class PriceAnalyzer:
    def __init__(self) -> None:
        self.settings = get_settings()

    def analyze(
        self,
        listing: ProductListing,
        authentic_price: float | None,
        authentic_mrp: float | None,
        brand_id: str | None = None,
        peer_median_price: float | None = None,
        reference_name: str = "",
        reference_listing: ProductListing | None = None,
    ) -> SignalScore:
        flags = []
        details = {"listing_price": listing.price, "authentic_price": authentic_price}
        ref_name = (
            (reference_listing.name if reference_listing else "")
            or reference_name
            or listing.metadata.get("compare_reference_name", "")
        )

        if not listing.price or listing.price <= 0:
            return SignalScore(
                "price_deviation", 8.0, self.settings.weight_price, ["price_unknown"], details
            )

        ref_price = authentic_mrp or authentic_price or listing.mrp or peer_median_price
        if brand_id:
            brand = get_brand(brand_id)
            if brand and not ref_price:
                lo, hi = brand.get("price_range_inr", [0, 0])
                ref_price = (lo + hi) / 2

        if not ref_price or ref_price <= 0:
            return SignalScore("price_deviation", 10.0, self.settings.weight_price, ["no_reference_price"], details)

        if peer_median_price and not authentic_price:
            details["peer_median_price"] = peer_median_price

        # Per-unit price when pack sizes differ (only from scraped sizes, never guessed)
        lv = parse_listing_variant(listing)
        rv = parse_listing_variant(reference_listing) if reference_listing else parse_listing_variant(ref_name)
        lu, ru, unit_dev = comparable_unit_prices(
            listing.price, listing.name, ref_price, ref_name,
            listing=listing, reference=reference_listing,
        ) if ref_name or reference_listing else (None, None, None)

        if lu is not None and ru is not None and unit_dev is not None:
            deviation_pct = unit_dev
            details["price_mode"] = "per_unit"
            details["listing_unit_price"] = lu
            details["reference_unit_price"] = ru
            details["listing_pack"] = lv.size_label
            details["reference_pack"] = rv.size_label
            if lv.size_label != rv.size_label:
                flags.append(f"different_pack_{lv.size_label}_vs_{rv.size_label}")
        else:
            deviation_pct = ((ref_price - listing.price) / ref_price) * 100
            details["price_mode"] = "absolute"

        details["deviation_pct"] = round(deviation_pct, 2)
        details["reference_price"] = ref_price

        score = 0.0
        threshold = self.settings.price_deviation_threshold_pct
        # Per-unit comparison: allow wider band (small packs often slightly pricier per gram)
        if details.get("price_mode") == "per_unit":
            threshold = max(threshold, 35.0)
            # Smaller packs legitimately cost more per gram — not a fake signal
            if deviation_pct < -15:
                flags.append("smaller_pack_premium_per_unit")
                return SignalScore(
                    "price_deviation", 0.0, self.settings.weight_price, flags, details
                )

        if deviation_pct > threshold:
            flags.append(f"price_{deviation_pct:.0f}pct_below_reference")
            score = min(100.0, 40.0 + (deviation_pct - threshold))
        elif deviation_pct < -25:
            flags.append("price_suspiciously_high")
            score = 20.0

        return SignalScore("price_deviation", score, self.settings.weight_price, flags, details)
