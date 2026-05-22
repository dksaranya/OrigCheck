"""Filter search results to exact product line + exact pack size from the user's link."""

from __future__ import annotations

from pipeline.product_variant import (
    attach_variant_metadata,
    compare_variants,
    enrich_listing_pack_size,
    parse_listing_variant,
    parse_variant,
)
from origcheck.types import ProductListing


def _reference_variant(reference: ProductListing | str):
    if isinstance(reference, ProductListing):
        return parse_listing_variant(reference)
    return parse_variant(reference)


def reference_pack_label(reference: ProductListing | str) -> str | None:
    if isinstance(reference, ProductListing):
        enrich_listing_pack_size(reference, reference.metadata.get("reference_url") or reference.url)
        return reference.metadata.get("pack_size") or parse_listing_variant(reference).size_label
    return parse_variant(reference).size_label


def filter_relevant_listings(
    listings: list[ProductListing],
    reference: ProductListing | str,
    min_line_similarity: float = 0.45,
    require_exact_size: bool = True,
) -> list[ProductListing]:
    """
    Keep only listings that match the reference product line AND pack size.
    If the user's link is 80g, only 80g listings are kept — not 30g or 100g.
    """
    ref_listing = reference if isinstance(reference, ProductListing) else None
    if ref_listing:
        enrich_listing_pack_size(ref_listing, ref_listing.metadata.get("reference_url") or ref_listing.url)

    ref = _reference_variant(reference)
    ref_has_size = ref.has_size
    if not ref.line_tokens and not ref.raw_name:
        return listings

    exact: list[tuple[float, ProductListing]] = []
    for listing in listings:
        enrich_listing_pack_size(listing)
        lv = parse_listing_variant(listing)
        match = compare_variants(ref, lv)
        attach_variant_metadata(listing, reference)

        if match.get("actives_conflict") or match.get("form_conflict") or not match["same_line"]:
            continue
        if match["line_similarity"] < min_line_similarity:
            continue
        if require_exact_size and ref_has_size and not match["size_match"]:
            continue

        exact.append((match["score"] + match["line_similarity"], listing))

    exact.sort(key=lambda x: x[0], reverse=True)
    return [l for _, l in exact]


def pick_best_official_candidate(
    candidates: list[ProductListing],
    reference: ProductListing | str,
) -> ProductListing | None:
    """Choose official-store listing matching reference variant + pack size."""
    if not candidates:
        return None
    ref = _reference_variant(reference)
    ref_name_l = ref.raw_name.lower() if hasattr(ref, "raw_name") else ""
    if isinstance(reference, ProductListing):
        ref_name_l = reference.name.lower()
    scored: list[tuple[float, ProductListing]] = []
    for c in candidates:
        enrich_listing_pack_size(c)
        if "pack of 2" in c.name.lower() and "pack of 2" not in ref_name_l:
            continue
        lv = parse_listing_variant(c)
        m = compare_variants(ref, lv)
        if m.get("actives_conflict") or m.get("form_conflict"):
            continue
        if m["exact_product"] or (m["same_line"] and m["size_match"]):
            scored.append((m["score"] + 2.0, c))
        elif m["same_line"] and not ref.has_size:
            scored.append((m["line_similarity"], c))
    if scored:
        scored.sort(key=lambda x: x[0], reverse=True)
        return scored[0][1]
    if not ref.has_size:
        return candidates[0]
    return None
