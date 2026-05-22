"""Extract pack size and specs from any product page HTML — no brand-specific rules."""

from __future__ import annotations

import json
import logging
import re

from pipeline.product_variant import enrich_listing_pack_size, extract_pack_size_from_text
from scrapers.http_fetcher import fetch_html, slug_to_product_name
from origcheck.types import ProductListing

logger = logging.getLogger(__name__)

PACK_KEY = re.compile(
    r"pack|quantity|weight|volume|net\s*wt|net\s*content|size|gram|ml\b|capacity",
    re.I,
)

# Generic JSON / embedded-state patterns (Flipkart, Amazon, Nykaa, Shopify themes, etc.)
KV_PATTERNS = (
    re.compile(r'"key"\s*:\s*"([^"]+)"\s*,\s*"value"\s*:\s*"([^"]+)"', re.I),
    re.compile(r'"title"\s*:\s*"([^"]+)"\s*,\s*"value"\s*:\s*"([^"]+)"', re.I),
    re.compile(
        r'"(?:packSize|pack_size|netQuantity|net_quantity|quantity|volume|sizeInGrams?|netWeight|net_weight)"\s*:\s*"?([^",}]+)"?',
        re.I,
    ),
)


def extract_specs_blob(html: str) -> str:
    """Collect specification text from embedded JSON / tables in any product page."""
    if not html:
        return ""

    parts: list[str] = []

    for pat in KV_PATTERNS[:2]:
        for m in pat.finditer(html):
            key, val = m.group(1), m.group(2)
            if val.strip() in ("1", "0", ""):
                continue
            if PACK_KEY.search(key) or extract_pack_size_from_text(val):
                parts.append(f"{key} {val}")

    for pat in KV_PATTERNS[2:]:
        for m in pat.finditer(html):
            parts.append(m.group(1))

    for block in re.findall(r'<script type="application/ld\+json">(.+?)</script>', html, re.S):
        try:
            data = json.loads(block)
        except json.JSONDecodeError:
            continue
        blob = json.dumps(data) if isinstance(data, (dict, list)) else str(data)
        found = extract_pack_size_from_text(blob)
        if found:
            parts.append(found[2])
        for m in PACK_KEY.finditer(blob):
            pass
        if PACK_KEY.search(blob):
            parts.append(blob[:500])

    return " ".join(parts)[:4000]


def extract_flipkart_pack_size(html: str, title: str = "", url: str = "") -> tuple[float, str, str] | None:
    """Read pack size from Flipkart variant swatches (50 g / 80 g buttons)."""
    from pipeline.product_variant import extract_pack_size_from_text, extract_pack_size_from_url

    found = extract_pack_size_from_url(url)
    if found:
        return found

    sizes: list[tuple[float, str, str]] = []
    seen: set[str] = set()
    for m in re.finditer(r">(\d+(?:\.\d+)?)\s*(g|ml)</", html, re.I):
        val = float(m.group(1))
        unit = m.group(2).lower()
        if unit in ("gm", "gms", "gram", "grams"):
            unit = "g"
        label = f"{int(val) if val == int(val) else val}{unit}"
        if label in seen:
            continue
        seen.add(label)
        sizes.append((val, unit, label))

    if not sizes:
        return extract_pack_size_from_text(title, html[:8000])

    sel = re.search(
        r'"selectedOptionValue"\s*:\s*"(\d+(?:\.\d+)?)\s*(g|ml)"',
        html,
        re.I,
    )
    if not sel:
        sel = re.search(
            r'class="[^"]*(?:selected|_3auQ3N)[^"]*"[^>]*>\s*(\d+(?:\.\d+)?)\s*(g|ml)\s*<',
            html,
            re.I,
        )
    if sel:
        val = float(sel.group(1))
        unit = sel.group(2).lower()
        label = f"{int(val) if val == int(val) else val}{unit}"
        return val, unit, label

    title_l = (title or "").lower()
    for val, unit, label in sizes:
        if label.lower() in title_l or label.lower().replace(" ", "") in title_l.replace(" ", ""):
            return val, unit, label

    if len(sizes) == 1:
        return sizes[0]
    return None


def merge_listing_fields(target: ProductListing, source: ProductListing) -> ProductListing:
    """Fill missing fields on target from a richer scrape."""
    if source.price and source.price > 0:
        target.price = source.price
    if source.mrp and source.mrp > 0:
        target.mrp = source.mrp
    if source.description and len(source.description) > len(target.description or ""):
        target.description = source.description
    if source.images and not target.images:
        target.images = source.images
    if source.seller_name and not target.seller_name:
        target.seller_name = source.seller_name
    if source.ingredients and not target.ingredients:
        target.ingredients = source.ingredients
    for key, val in source.metadata.items():
        if val and not target.metadata.get(key):
            target.metadata[key] = val
    if source.metadata.get("specs_text"):
        prev = target.metadata.get("specs_text", "")
        target.metadata["specs_text"] = f"{prev} {source.metadata['specs_text']}".strip()
    return target


def enrich_from_product_page(
    listing: ProductListing,
    url: str,
    category: str = "",
) -> ProductListing:
    """
    Fetch product HTML and extract pack size + specs dynamically.
    Falls back to platform product parser when available.
    """
    from pipeline.url_parser import detect_platform_from_url
    from scrapers.http_product import fetch_product_page

    platform = listing.platform or detect_platform_from_url(url) or "unknown"
    referers = {
        "amazon": "https://www.amazon.in/",
        "flipkart": "https://www.flipkart.com/",
        "nykaa": "https://www.nykaa.com/",
        "meesho": "https://www.meesho.com/",
    }

    status, html = fetch_html(url, referer=referers.get(platform))
    if html and len(html) > 500:
        specs = extract_specs_blob(html)
        if specs:
            listing.metadata["specs_text"] = specs
        if platform == "flipkart":
            fk_pack = extract_flipkart_pack_size(html, listing.name, url)
            if fk_pack:
                listing.metadata["pack_size_value"] = fk_pack[0]
                listing.metadata["pack_size_unit"] = fk_pack[1]
                listing.metadata["pack_size"] = fk_pack[2]
                listing.metadata["pack_size_source"] = "flipkart_variant"

    parsed = fetch_product_page(url, platform, category)
    if parsed and parsed.name:
        if not listing.name or len(parsed.name) > len(listing.name):
            listing.name = parsed.name
        merge_listing_fields(listing, parsed)

    if not listing.name or len(listing.name) < 5:
        listing.name = slug_to_product_name(url) or listing.name

    return enrich_listing_pack_size(listing, url)
