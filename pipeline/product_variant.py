"""Parse pack size and product line — compare exact SKU, not just brand."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING
from urllib.parse import unquote, urlparse

if TYPE_CHECKING:
    from origcheck.types import ProductListing

# 30g, 80 g, 50gm, 30 ml — must have unit (avoids bare "SPF 50")
SIZE_RE = re.compile(
    r"(?<!\d)(\d+(?:\.\d+)?)\s*(g|gm|gms|gram|grams|kg|ml|l)\b",
    re.I,
)

# In URL slugs: ...-80g-..., .../50gm/..., 80-g
URL_SLUG_SIZE_RE = re.compile(
    r"[\-/](\d+(?:\.\d+)?)[\-_]?(g|gm|gms|gram|grams|ml|l)(?:[\-/]|$)",
    re.I,
)

# JSON / spec fields: "quantity": "80g", Net Wt: 50 g
SPEC_SIZE_RE = re.compile(
    r"(?:net\s*(?:wt|weight|content)|quantity|pack\s*size|size|volume|content)\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*(g|gm|gms|gram|grams|ml|l)\b",
    re.I,
)

SPF_RE = re.compile(r"spf\s*(\d+)", re.I)

LINE_NOISE = re.compile(
    r"\b(buy|get|free|offer|sale|iso|certified|ctri|in-?vivo|tested|pa\++|pa\+\+\+\+|"
    r"uva|uvb|broad\s*spectrum|protection|with|for|the|new|original|pack|of)\b",
    re.I,
)

VARIANT_MARKERS = (
    "aqua gel", "aqua ultra", "matte", "spray", "invisible", "oil-free", "oil free",
    "quick-absorbing", "long lasting", "pore minimizing", "hyaluronic",
    "niacinamide", "vitamin c", "salicylic", "ceramide", "retinol", "kojic",
)

# Distinctive actives — must match when reference specifies one (hyaluronic ≠ niacinamide)
DISTINCTIVE_ACTIVES = frozenset({
    "hyaluronic", "niacinamide", "vitamin_c", "salicylic", "ceramide", "retinol",
    "kojic", "matte", "spray", "invisible",
})

# Product form — sunscreen ≠ serum even when actives overlap
PRODUCT_FORMS = frozenset({
    "sunscreen", "serum", "face_wash", "moisturizer", "cleanser", "shampoo",
    "conditioner", "foundation", "primer", "toner", "lipstick",
})

FORM_PHRASES = (
    ("face wash", "face_wash"),
    ("sunscreen", "sunscreen"),
    ("serum", "serum"),
    ("moisturizer", "moisturizer"),
    ("cleanser", "cleanser"),
    ("shampoo", "shampoo"),
    ("conditioner", "conditioner"),
    ("foundation", "foundation"),
    ("primer", "primer"),
    ("lipstick", "lipstick"),
    ("toner", "toner"),
)


@dataclass
class ProductVariant:
    size_value: float | None = None
    size_unit: str | None = None  # g or ml
    size_label: str | None = None
    spf: int | None = None
    line_tokens: frozenset[str] = field(default_factory=frozenset)
    raw_name: str = ""

    @property
    def has_size(self) -> bool:
        return self.size_value is not None and self.size_value > 0

    def unit_price(self, price: float) -> float | None:
        if not self.has_size or not price or price <= 0:
            return None
        return round(price / self.size_value, 2)


def _normalize_unit(raw: str) -> str:
    u = raw.lower()
    if u in ("g", "gm", "gms", "gram", "grams"):
        return "g"
    if u in ("ml",):
        return "ml"
    if u in ("l",):
        return "ml"  # treat litres as ml base
    if u == "kg":
        return "g"
    return u


def _to_base_amount(value: float, unit: str) -> tuple[float, str]:
    if unit == "kg":
        return value * 1000, "g"
    if unit == "l":
        return value * 1000, "ml"
    return value, unit


def _make_size_label(value: float, unit: str) -> str:
    base, norm = _to_base_amount(value, unit)
    if base == int(base):
        return f"{int(base)}{norm}"
    return f"{base}{norm}"


def _is_spf_false_positive(text: str, match_start: int) -> bool:
    """Skip '50g' matches that are actually 'SPF 50' without a unit."""
    prefix = text[max(0, match_start - 8) : match_start].lower()
    return "spf" in prefix or "pa+" in prefix


def extract_pack_size_from_text(*texts: str) -> tuple[float, str, str] | None:
    """Return (size_value, size_unit, size_label) from any text blob."""
    for raw in texts:
        if not raw:
            continue
        text = unquote(raw)
        lower = text.lower()

        for pat in (SPEC_SIZE_RE, SIZE_RE):
            for m in pat.finditer(lower):
                if pat is SIZE_RE and _is_spf_false_positive(lower, m.start()):
                    continue
                val = float(m.group(1))
                unit = _normalize_unit(m.group(2))
                base, norm = _to_base_amount(val, unit)
                if base > 0:
                    return base, norm, _make_size_label(val, unit)

    return None


def extract_pack_size_from_url(url: str) -> tuple[float, str, str] | None:
    if not url:
        return None
    path = urlparse(url).path.lower()
    query = urlparse(url).query.lower()
    blob = f"{path} {query}"

    for m in URL_SLUG_SIZE_RE.finditer(blob):
        val = float(m.group(1))
        unit = _normalize_unit(m.group(2))
        base, norm = _to_base_amount(val, unit)
        if base > 0:
            return base, norm, _make_size_label(val, unit)

    return extract_pack_size_from_text(path.replace("-", " "), path)


def enrich_listing_pack_size(listing: "ProductListing", url: str | None = None) -> "ProductListing":
    """
    Detect pack size from the product link + scraped fields (automatic, never hardcoded).
    Stores pack_size on listing.metadata for matching and display.
    """
    if listing.metadata.get("pack_size_value") and listing.metadata.get("pack_size_unit"):
        listing.metadata.setdefault(
            "pack_size",
            _make_size_label(
                float(listing.metadata["pack_size_value"]),
                listing.metadata["pack_size_unit"],
            ),
        )
        return listing

    product_url = url or listing.url or listing.metadata.get("reference_url", "")
    found = extract_pack_size_from_url(product_url)
    if not found:
        found = extract_pack_size_from_text(
            listing.name,
            listing.description,
            listing.metadata.get("specs_text", ""),
            listing.metadata.get("html_specs", ""),
            listing.metadata.get("raw_title", ""),
        )

    if found:
        value, unit, label = found
        listing.metadata["pack_size_value"] = value
        listing.metadata["pack_size_unit"] = unit
        listing.metadata["pack_size"] = label
        listing.metadata["pack_size_source"] = (
            "url" if extract_pack_size_from_url(product_url) else "page"
        )
        # Append to name only for internal matching if name lacks size
        if label and label.lower() not in listing.name.lower():
            listing.metadata["match_name"] = f"{listing.name} {label}".strip()
    else:
        listing.metadata["match_name"] = listing.name

    return listing


def listing_match_text(listing: "ProductListing | str") -> str:
    if isinstance(listing, str):
        return listing
    return (
        listing.metadata.get("match_name")
        or listing.name
        or ""
    )


def parse_listing_variant(listing: "ProductListing | str", url: str = "") -> ProductVariant:
    """Parse variant using auto-detected pack size from link + page."""
    if isinstance(listing, str):
        return parse_variant(listing)

    enrich_listing_pack_size(listing, url or listing.url)
    text = listing_match_text(listing)
    variant = parse_variant(text)

    if not variant.has_size and listing.metadata.get("pack_size_value"):
        value = float(listing.metadata["pack_size_value"])
        unit = listing.metadata.get("pack_size_unit", "g")
        variant.size_value = value
        variant.size_unit = unit
        variant.size_label = listing.metadata.get("pack_size") or _make_size_label(value, unit)

    variant.raw_name = listing.name
    return variant


def parse_variant(name: str) -> ProductVariant:
    if not name:
        return ProductVariant()

    text = name.strip()
    lower = text.lower()

    size_value = None
    size_unit = None
    size_label = None
    for m in SIZE_RE.finditer(lower):
        if _is_spf_false_positive(lower, m.start()):
            continue
        val = float(m.group(1))
        unit = _normalize_unit(m.group(2))
        size_value, size_unit = _to_base_amount(val, unit)
        size_label = _make_size_label(val, unit)
        break

    spf = None
    spf_m = SPF_RE.search(lower)
    if spf_m:
        spf = int(spf_m.group(1))

    # Product line tokens (without size/brand noise)
    cleaned = SIZE_RE.sub(" ", lower)
    cleaned = re.sub(r"\d+\s*%", " ", cleaned)
    cleaned = SPF_RE.sub(" ", cleaned)
    cleaned = LINE_NOISE.sub(" ", cleaned)
    cleaned = re.sub(r"[^\w\s]", " ", cleaned)

    tokens = {
        t for t in cleaned.split()
        if len(t) >= 3 and t not in {"spf", "cream", "face"}
    }
    for phrase, form_token in FORM_PHRASES:
        if phrase in lower:
            tokens.add(form_token)

    # sunscreen / serum kept as strong line signals
    if "sunscreen" in lower:
        tokens.add("sunscreen")
    if re.search(r"\bserum\b", lower) and "sunscreen" not in lower:
        tokens.add("serum")

    for marker in VARIANT_MARKERS:
        if marker.replace("-", " ") in lower or marker in lower:
            key = marker.replace(" ", "_").replace("-", "_")
            tokens.add(key)

    if "niacinamide" in lower or "c-cinamide" in lower or "c cinamide" in lower:
        tokens.add("niacinamide")
    if re.search(r"c[\s-]?cinamide", lower):
        tokens.add("c_cinamide")
    if re.search(r"vitamin\s*c\b", lower):
        tokens.add("vitamin_c")

    return ProductVariant(
        size_value=size_value,
        size_unit=size_unit,
        size_label=size_label,
        spf=spf,
        line_tokens=frozenset(tokens),
        raw_name=text,
    )


def _distinctive_actives(variant: ProductVariant) -> frozenset[str]:
    return variant.line_tokens & DISTINCTIVE_ACTIVES


def _product_forms(variant: ProductVariant) -> frozenset[str]:
    return variant.line_tokens & PRODUCT_FORMS


def _forms_compatible(reference: ProductVariant, listing: ProductVariant) -> bool:
    """Sunscreen must not match serum, face wash, etc."""
    ref_forms = _product_forms(reference)
    list_forms = _product_forms(listing)
    if not ref_forms or not list_forms:
        return True
    return bool(ref_forms & list_forms)


def _actives_compatible(reference: ProductVariant, listing: ProductVariant) -> bool:
    """Hyaluronic reference must not match niacinamide listing, etc."""
    if not _forms_compatible(reference, listing):
        return False
    ref_actives = _distinctive_actives(reference)
    if not ref_actives:
        return True
    list_actives = _distinctive_actives(listing)
    if not list_actives:
        return True
    return bool(ref_actives & list_actives)


def _line_similarity(a: ProductVariant, b: ProductVariant) -> float:
    if not _forms_compatible(a, b):
        return 0.0
    if not _actives_compatible(a, b):
        return 0.0
    if not a.line_tokens or not b.line_tokens:
        return 0.0
    inter = a.line_tokens & b.line_tokens
    union = a.line_tokens | b.line_tokens
    if not union:
        return 0.0
    score = len(inter) / len(union)
    # SPF must match when both known
    if a.spf and b.spf and a.spf != b.spf:
        score *= 0.3
    elif a.spf and b.spf and a.spf == b.spf:
        score = min(1.0, score + 0.15)
    return score


def _size_match(a: ProductVariant, b: ProductVariant, tolerance_pct: float = 5.0) -> bool:
    if not a.has_size or not b.has_size:
        return False
    if a.size_unit != b.size_unit:
        return False
    diff = abs(a.size_value - b.size_value) / max(a.size_value, b.size_value)
    return diff <= tolerance_pct / 100


def compare_variants(reference: ProductVariant, listing: ProductVariant) -> dict:
    if not _forms_compatible(reference, listing):
        return {
            "line_similarity": 0.0,
            "same_line": False,
            "size_match": False,
            "exact_product": False,
            "same_line_diff_size": False,
            "actives_conflict": True,
            "form_conflict": True,
            "score": 0.0,
        }

    if not _actives_compatible(reference, listing):
        return {
            "line_similarity": 0.0,
            "same_line": False,
            "size_match": False,
            "exact_product": False,
            "same_line_diff_size": False,
            "actives_conflict": True,
            "form_conflict": False,
            "score": 0.0,
        }

    line_sim = _line_similarity(reference, listing)
    # C-Cinamide line must match when reference is C-Cinamide (not generic niacinamide)
    if "c_cinamide" in reference.line_tokens and "c_cinamide" not in listing.line_tokens:
        line_sim *= 0.25
    same_line = line_sim >= 0.45
    size_ok = _size_match(reference, listing)
    ref_has_size = reference.has_size
    list_has_size = listing.has_size

    if same_line and ref_has_size and list_has_size:
        exact_product = size_ok
        same_line_diff_size = not size_ok
    elif same_line and not ref_has_size and not list_has_size:
        exact_product = True
        same_line_diff_size = False
    elif same_line and ref_has_size and not list_has_size:
        exact_product = False
        same_line_diff_size = False
    else:
        exact_product = False
        same_line_diff_size = False

    return {
        "line_similarity": round(line_sim, 3),
        "same_line": same_line,
        "size_match": size_ok,
        "exact_product": exact_product,
        "same_line_diff_size": same_line_diff_size,
        "actives_conflict": False,
        "form_conflict": False,
        "score": line_sim + (1.0 if size_ok else 0.0),
    }


def build_product_search_query(name: str, brand: str = "") -> str:
    """High-signal search query from scraped product name — keeps line + form."""
    if not name:
        return brand or ""

    lower = name.lower()
    brand_part = brand or ""
    if not brand_part:
        m = re.match(
            r"^(The Derma Co|Neutrogena|Lakmé|Lakme|Mamaearth|boAt|Noise|Nike|Puma|Adidas)",
            name,
            re.I,
        )
        if m:
            brand_part = m.group(1)

    line_bits: list[str] = []
    if re.search(r"c[\s-]?cinamide", lower):
        line_bits.append("c-cinamide")
    elif "hyaluronic" in lower and "sunscreen" in lower:
        line_bits.append("hyaluronic")
    elif re.search(r"sali[\s-]?cinamide", lower):
        line_bits.append("sali-cinamide")
    elif "kojic" in lower:
        line_bits.append("kojic")

    spf_m = re.search(r"spf\s*(\d+)", lower)
    spf = f"SPF {spf_m.group(1)}" if spf_m else ""

    parts = [brand_part] if brand_part else []
    parts.extend(line_bits)
    if "sunscreen" in lower:
        parts.extend(["sunscreen", spf or "SPF 50"])
    elif "serum" in lower:
        parts.append("serum")
    elif "face wash" in lower:
        parts.extend(["face", "wash"])

    query = re.sub(r"\s+", " ", " ".join(p for p in parts if p)).strip()
    return query if len(query) >= 8 else name[:80]


def attach_variant_metadata(listing, reference: "ProductListing | str") -> dict:
    ref = (
        parse_listing_variant(reference)
        if not isinstance(reference, str)
        else parse_variant(reference)
    )
    if not isinstance(listing, str):
        enrich_listing_pack_size(listing)
    lv = (
        parse_listing_variant(listing)
        if not isinstance(listing, str)
        else parse_variant(listing)
    )
    match = compare_variants(ref, lv)
    if not isinstance(listing, str):
        listing.metadata["pack_size"] = lv.size_label
        listing.metadata["variant_match"] = (
            "exact" if match["exact_product"]
            else "different_size" if match["same_line_diff_size"]
            else "weak"
        )
    return match


def comparable_unit_prices(
    listing_price: float,
    listing_name: str,
    reference_price: float,
    reference_name: str,
    listing: "ProductListing | None" = None,
    reference: "ProductListing | None" = None,
) -> tuple[float | None, float | None, float | None]:
    """
    Returns (listing_unit_price, reference_unit_price, deviation_pct).
    deviation_pct is vs reference per-unit price (positive = cheaper per unit).
    """
    lv = parse_listing_variant(listing) if listing else parse_variant(listing_name)
    rv = parse_listing_variant(reference) if reference else parse_variant(reference_name)
    if not lv.has_size or not rv.has_size or lv.size_unit != rv.size_unit:
        return None, None, None
    lu = lv.unit_price(listing_price)
    ru = rv.unit_price(reference_price)
    if not lu or not ru or ru <= 0:
        return lu, ru, None
    deviation = ((ru - lu) / ru) * 100
    return lu, ru, round(deviation, 1)


def price_compare_pct(
    listing_price: float,
    listing_name: str,
    reference_price: float,
    reference_name: str,
    listing: "ProductListing | None" = None,
    reference: "ProductListing | None" = None,
) -> tuple[float, str]:
    """
    Price deviation % for display/scoring.
    Uses per-unit price when pack sizes differ; raw price when sizes match.
    """
    lv = parse_listing_variant(listing) if listing else parse_variant(listing_name)
    rv = parse_listing_variant(reference) if reference else parse_variant(reference_name)
    if lv.has_size and rv.has_size and lv.size_unit == rv.size_unit:
        if _size_match(rv, lv):
            if reference_price > 0:
                return round(((reference_price - listing_price) / reference_price) * 100, 1), "absolute"
        else:
            _, _, unit_dev = comparable_unit_prices(
                listing_price,
                listing_name,
                reference_price,
                reference_name,
                listing=listing,
                reference=reference,
            )
            if unit_dev is not None:
                return unit_dev, "per_unit"
    if reference_price > 0 and listing_price > 0:
        return round(((reference_price - listing_price) / reference_price) * 100, 1), "absolute"
    return 0.0, "unknown"
