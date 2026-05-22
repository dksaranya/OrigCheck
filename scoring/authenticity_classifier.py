"""Final authenticity label: original, sale, suspicious, fake."""

from __future__ import annotations

from pipeline.product_variant import (
    comparable_unit_prices,
    parse_listing_variant,
    price_compare_pct,
)
from scoring.listing_context import is_trusted_marketplace
from scoring.sale_detector import SaleDetector
from origcheck.types import FakeRiskResult, MatchResult, ProductListing

SaleDetectorInstance = SaleDetector()


def classify_listing(
    listing: ProductListing,
    reference: ProductListing,
    risk: FakeRiskResult,
    match: MatchResult | None,
    is_reference: bool = False,
) -> dict:
    """
    Produce consumer-facing authenticity classification.

    Labels:
      - reference — user's pasted product
      - likely_authentic — matches reference, low risk
      - likely_authentic_sale — real product at promotional price
      - suspicious — mixed or insufficient signals
      - likely_fake — strong counterfeit indicators
    """
    if is_reference:
        rv = parse_listing_variant(reference)
        return {
            "authenticity_label": "reference",
            "authenticity_display": "Your Reference Product",
            "authenticity_reason": "This is the product link you provided — compared against the brand official site and other marketplaces.",
            "is_likely_sale": False,
            "price_vs_reference_pct": 0.0,
            "pack_size": rv.size_label or reference.metadata.get("pack_size"),
        }

    if listing.metadata.get("is_brand_official") or (
        listing.is_official and str(listing.platform).startswith("official_")
    ):
        return {
            "authenticity_label": "brand_official",
            "authenticity_display": "Brand Official — Source of Truth",
            "authenticity_reason": (
                f"Listed on the brand's official store ({listing.brand or 'manufacturer site'}). "
                "This is the authentic baseline used to score other sellers."
            ),
            "is_likely_sale": False,
            "price_vs_reference_pct": 0.0,
        }

    compare_ref = reference
    ref_price = compare_ref.price or compare_ref.mrp or 0
    price_pct, price_mode = price_compare_pct(
        listing.price, listing.name, ref_price, compare_ref.name,
        listing=listing, reference=compare_ref,
    )
    lv = parse_listing_variant(listing)
    rv = parse_listing_variant(compare_ref)
    pack_note = ""
    if lv.size_label and rv.size_label and lv.size_label != rv.size_label:
        lu, ru, _ = comparable_unit_prices(
            listing.price, listing.name, ref_price, compare_ref.name,
            listing=listing, reference=compare_ref,
        )
        if lu and ru:
            pack_note = (
                f" Compared per {lv.size_unit or 'unit'}: "
                f"₹{lu}/{lv.size_unit} vs official ₹{ru}/{rv.size_unit} ({rv.size_label} pack)."
            )

    text_sim = match.text_similarity if match else 0.0
    is_match = match.is_likely_match if match else False

    # Different pack (e.g. 30g vs 80g) — judge on per-unit price, not raw ₹ gap
    if listing.metadata.get("variant_match") == "different_size":
        lu, ru, unit_dev = comparable_unit_prices(
            listing.price, listing.name, ref_price, compare_ref.name,
            listing=listing, reference=compare_ref,
        )
        reason = (
            f"Same product line in a {lv.size_label or 'smaller'} pack "
            f"(official is {rv.size_label or 'another size'}). "
        )
        if lu and ru:
            reason += f"Per-{lv.size_unit or 'g'}: ₹{lu} vs official ₹{ru}."
        if unit_dev is not None and unit_dev <= 35:
            return {
                "authenticity_label": "likely_authentic",
                "authenticity_display": "Likely Authentic — Different Pack Size",
                "authenticity_reason": reason + " Price per gram is in a normal range for a smaller pack.",
                "is_likely_sale": False,
                "price_vs_reference_pct": price_pct,
                "price_compare_mode": price_mode,
                "pack_size": lv.size_label,
                "text_similarity": text_sim,
            }

    is_sale, sale_conf, sale_flags, sale_reason = SaleDetectorInstance.detect(
        listing,
        reference.price,
        reference.mrp or reference.price,
        reference_name=reference.name,
        reference_listing=reference,
    )

    # Strong fake indicators
    fake_flags = {"typo_squatting", "brand_not_in_title", "missing_ingredients", "unknown_seller"}
    has_fake_signal = any(
        any(ff in f for ff in fake_flags) for f in risk.triggered_flags
    )

    if risk.overall_score >= 65 or (risk.overall_score >= 50 and has_fake_signal and not is_sale):
        label = "likely_fake"
        display = "Likely Fake / Counterfeit"
        reason = _build_fake_reason(risk, text_sim, price_pct, match)
    elif is_sale and text_sim >= 0.7 and risk.overall_score < 55:
        label = "likely_authentic_sale"
        display = "Likely Authentic — On Sale"
        reason = sale_reason or (
            f"Product name closely matches your reference ({text_sim:.0%} similarity) and "
            f"the {price_pct:.0f}% lower price appears to be a promotional discount."
        )
    elif risk.overall_score <= 25 and (is_match or text_sim >= 0.78):
        label = "likely_authentic"
        display = "Likely Authentic"
        reason = (
            f"Strong match to your reference product ({text_sim:.0%} name similarity) "
            f"with low anomaly score ({risk.overall_score:.0f}/100)."
        )
    elif risk.overall_score <= 40 and text_sim >= 0.72 and price_pct <= 20:
        label = "likely_authentic"
        display = "Likely Authentic"
        reason = f"Good product match and price within normal range of your reference."
    elif (
        is_trusted_marketplace(listing)
        and text_sim >= 0.70
        and risk.overall_score <= 45
        and (price_pct <= 40 or price_mode == "per_unit")
        and not has_fake_signal
    ):
        label = "likely_authentic"
        display = "Likely Authentic"
        size_bit = f" ({lv.size_label})" if lv.size_label else ""
        reason = (
            f"Same product line on {listing.platform.title()}{size_bit} "
            f"({text_sim:.0%} name match"
            + (f", per-unit price within {abs(price_pct):.0f}% of official" if price_mode == "per_unit" else f", price within {abs(price_pct):.0f}% of official")
            + ")."
            + pack_note
        )
    else:
        label = "suspicious"
        display = "Suspicious — Verify Before Buying"
        reason = _build_suspicious_reason(risk, text_sim, price_pct, is_sale)

    return {
        "authenticity_label": label,
        "authenticity_display": display,
        "authenticity_reason": reason,
        "is_likely_sale": is_sale,
        "sale_confidence": sale_conf,
        "sale_flags": sale_flags,
        "price_vs_reference_pct": price_pct,
        "price_compare_mode": price_mode,
        "pack_size": lv.size_label,
        "text_similarity": text_sim,
    }


def _build_fake_reason(risk, text_sim, price_pct, match) -> str:
    parts = [f"Risk score {risk.overall_score:.0f}/100."]
    if price_pct > 35:
        parts.append(f"Price is {price_pct:.0f}% below your reference without clear sale indicators.")
    if text_sim < 0.75:
        parts.append(f"Product name only {text_sim:.0%} similar to reference — possible typo-squat or wrong item.")
    if risk.triggered_flags:
        parts.append(f"Flags: {', '.join(risk.triggered_flags[:4])}.")
    return " ".join(parts)


def _build_suspicious_reason(risk, text_sim, price_pct, is_sale) -> str:
    parts = []
    if text_sim < 0.75:
        parts.append(f"Name similarity to reference is only {text_sim:.0%}.")
    if price_pct > 25 and not is_sale:
        parts.append(f"Price is {price_pct:.0f}% lower than reference without confirmed sale signals.")
    if risk.triggered_flags:
        parts.append(f"Anomaly flags: {', '.join(risk.triggered_flags[:3])}.")
    return " ".join(parts) if parts else "Some signals could not be verified — compare seller and packaging carefully."


def _platform_display(platform_id: str) -> str:
    if not platform_id:
        return "this marketplace"
    pid = str(platform_id).replace("official_", "")
    return pid.replace("_", " ").title()


def classify_pasted_link(
    pasted: ProductListing,
    official: ProductListing | None,
    risk: FakeRiskResult,
    match: MatchResult | None,
    source_platform: str = "",
) -> dict:
    """
    Verdict for the user's pasted link vs brand official site (step 1 — before cross-platform).
    """
    platform_name = _platform_display(source_platform or pasted.platform)
    rv = parse_listing_variant(pasted)
    pack = rv.size_label or pasted.metadata.get("pack_size")

    if pasted.is_official or pasted.metadata.get("is_brand_official"):
        return {
            "authenticity_label": "brand_official",
            "authenticity_display": "Authentic — Brand Official Site",
            "authenticity_reason": (
                "You pasted a link from the brand's official store. "
                "This is the authentic source of truth used to verify other sellers."
            ),
            "is_likely_sale": False,
            "price_vs_reference_pct": 0.0,
            "pack_size": pack,
            "text_similarity": 1.0,
            "step": "link_verification",
        }

    if not official:
        return {
            "authenticity_label": "unverified",
            "authenticity_display": "Could Not Verify Against Brand Site",
            "authenticity_reason": (
                f"We understood the product from your {platform_name} link but could not find "
                "the matching listing on the brand's official website. "
                "Cross-platform results below are still checked for counterfeits."
            ),
            "is_likely_sale": False,
            "price_vs_reference_pct": 0.0,
            "pack_size": pack,
            "text_similarity": match.text_similarity if match else 0.0,
            "step": "link_verification",
        }

    base = classify_listing(pasted, official, risk, match, is_reference=False)
    label = base["authenticity_label"]
    reason = base["authenticity_reason"]
    display = base["authenticity_display"]

    if label == "likely_authentic":
        display = "Your Link Looks Authentic"
        reason = (
            f"The {platform_name} listing matches the brand official product "
            f"({base.get('text_similarity', 0):.0%} name match, risk {risk.overall_score:.0f}/100). "
            + reason
        )
    elif label == "likely_authentic_sale":
        display = "Your Link Looks Authentic — On Sale"
        reason = (
            f"The {platform_name} listing matches the official product at a lower price "
            f"({base.get('price_vs_reference_pct', 0):.0f}% below brand site). "
            + (base.get("authenticity_reason") or "")
        )
    elif label == "likely_fake":
        display = "Your Link May Be Fake"
        reason = (
            f"The {platform_name} listing does not match the brand official product. "
            + reason
        )
    elif label == "suspicious":
        display = "Your Link Is Suspicious — Verify Before Buying"
        reason = (
            f"We compared your {platform_name} link with the brand official listing and found mixed signals. "
            + reason
        )

    return {
        **base,
        "authenticity_label": label,
        "authenticity_display": display,
        "authenticity_reason": reason,
        "pack_size": pack or base.get("pack_size"),
        "step": "link_verification",
    }


LEGIT_LABELS = frozenset({"likely_authentic", "likely_authentic_sale"})
FAKE_LABELS = frozenset({"likely_fake"})
SUSPICIOUS_LABELS = frozenset({"suspicious"})


def split_marketplace_results(results: list[dict]) -> tuple[list[dict], list[dict]]:
    """Split cross-platform hits into legit (price-sorted) and fake listings."""
    marketplace = [
        r for r in results
        if r.get("authenticity", {}).get("authenticity_label") not in (
            "reference", "brand_official", "unverified"
        )
    ]
    legit = sorted(
        [r for r in marketplace if r.get("authenticity", {}).get("authenticity_label") in LEGIT_LABELS],
        key=lambda x: (x.get("listing") or {}).get("price") or 999999,
    )
    fake = sorted(
        [
            r for r in marketplace
            if r.get("authenticity", {}).get("authenticity_label") in FAKE_LABELS | SUSPICIOUS_LABELS
        ],
        key=lambda x: -((x.get("risk") or {}).get("overall_score") or 0),
    )
    return legit, fake
