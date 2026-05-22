"""HTTP search and product fetch for Shopify-based brand official stores."""

from __future__ import annotations

import logging
import re
from typing import TYPE_CHECKING
from urllib.parse import quote_plus, urljoin

from bs4 import BeautifulSoup

from pipeline.product_variant import enrich_listing_pack_size, extract_pack_size_from_text
from origcheck.types import ProductListing

if TYPE_CHECKING:
    pass

logger = logging.getLogger(__name__)


def _session():
    from curl_cffi import requests
    return requests.Session(impersonate="chrome120")


def _parse_price(text: str) -> float:
    if not text:
        return 0.0
    cleaned = re.sub(r"[^\d.]", "", text.replace(",", ""))
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def _shopify_price(raw) -> float:
    try:
        val = float(raw)
    except (TypeError, ValueError):
        return 0.0
    if val >= 1000:
        return round(val / 100.0, 2)
    return val


def _variant_pack(variant: dict) -> tuple[float, str, str] | None:
    parts = [
        str(variant.get("title", "")),
        str(variant.get("option1", "")),
        str(variant.get("option2", "")),
        str(variant.get("option3", "")),
        str(variant.get("sku", "")),
    ]
    return extract_pack_size_from_text(" ".join(parts))


def _pick_variant(
    variants: list[dict],
    match_listing: ProductListing | None,
) -> dict:
    if not variants:
        return {}
    if not match_listing:
        return variants[0]

    target_val = match_listing.metadata.get("pack_size_value")
    target_unit = match_listing.metadata.get("pack_size_unit")
    if target_val is not None and target_unit:
        tv, tu = float(target_val), str(target_unit)
        for v in variants:
            found = _variant_pack(v)
            if found and found[0] == tv and found[1] == tu:
                return v
        for v in variants:
            found = _variant_pack(v)
            if found and found[1] == tu:
                diff = abs(found[0] - tv) / max(tv, found[0])
                if diff <= 0.05:
                    return v

    return variants[0]


def search_shopify_store(
    base_url: str,
    query: str,
    brand_name: str,
    platform_id: str,
    category: str = "",
    limit: int = 8,
) -> list[ProductListing]:
    base_url = base_url.rstrip("/")
    session = _session()
    try:
        r = session.get(
            f"{base_url}/search?q={quote_plus(query)}",
            timeout=30,
            headers={"Accept-Language": "en-IN,en;q=0.9"},
        )
        if r.status_code != 200:
            return []
        html = r.text
    except Exception as e:
        logger.warning("Shopify brand search failed %s: %s", base_url, e)
        return []

    results: list[ProductListing] = []
    seen: set[str] = set()
    soup = BeautifulSoup(html, "html.parser")

    for a in soup.select("a[href*='/products/']"):
        href = a.get("href", "").split("?")[0]
        if not href or href in seen:
            continue
        title = (a.get("title") or a.get_text(strip=True) or "").strip()
        if len(title) < 12:
            continue
        seen.add(href)
        full_url = href if href.startswith("http") else urljoin(base_url, href)
        price = 0.0
        parent = a.find_parent("div") or a
        for sel in (".price", "[class*='price']", ".money"):
            pe = parent.select_one(sel)
            if pe:
                price = _parse_price(pe.get_text())
                if price:
                    break
        results.append(ProductListing(
            name=title[:250],
            price=price,
            platform=platform_id,
            brand=brand_name,
            category=category,
            url=full_url,
            is_official=True,
            metadata={"source": "brand_http_search", "search_snapshot": not price},
        ))
        if len(results) >= limit:
            return results

    return results


def search_shopify_catalog(
    base_url: str,
    reference: ProductListing,
    brand_name: str,
    platform_id: str,
    category: str = "",
    limit: int = 8,
) -> list[ProductListing]:
    """
    Search full Shopify catalog via products.json — HTML site search often misses products.
    Ranks by variant match to the user's reference (form, actives, pack line).
    """
    from pipeline.product_variant import compare_variants, parse_listing_variant

    base_url = base_url.rstrip("/")
    session = _session()
    ref_v = parse_listing_variant(reference)
    scored: list[tuple[float, str, str]] = []

    for page in range(1, 4):
        try:
            r = session.get(
                f"{base_url}/products.json?limit=250&page={page}",
                timeout=35,
            )
            if r.status_code != 200:
                break
            products = r.json().get("products") or []
            if not products:
                break
        except Exception as e:
            logger.debug("Shopify catalog page %s failed: %s", page, e)
            break

        for p in products:
            title = (p.get("title") or "").strip()
            handle = p.get("handle") or ""
            if len(title) < 10 or not handle:
                continue
            if title.lower().startswith("free"):
                continue
            if "pack of 2" in title.lower() and "pack of 2" not in (reference.name or "").lower():
                continue
            tmp = ProductListing(
                name=title,
                price=0.0,
                platform=platform_id,
                brand=brand_name,
                category=category,
                url=f"{base_url}/products/{handle}",
                is_official=True,
            )
            lv = parse_listing_variant(tmp)
            m = compare_variants(ref_v, lv)
            if m.get("actives_conflict") or m.get("form_conflict") or not m["same_line"]:
                continue
            scored.append((m["score"] + m["line_similarity"], title, handle))

    scored.sort(key=lambda x: x[0], reverse=True)
    results: list[ProductListing] = []
    seen_handles: set[str] = set()
    for _, title, handle in scored:
        if handle in seen_handles:
            continue
        seen_handles.add(handle)
        url = f"{base_url}/products/{handle}"
        detailed = fetch_shopify_product(url, brand_name, platform_id, category, reference)
        if detailed and detailed.name:
            detailed.metadata["source"] = "brand_shopify_catalog"
            results.append(detailed)
        if len(results) >= limit:
            break
    return results


def fetch_shopify_product(
    url: str,
    brand_name: str,
    platform_id: str,
    category: str = "",
    match_listing: ProductListing | None = None,
) -> ProductListing | None:
    """Fetch product via Shopify .js — variant chosen dynamically from page data."""
    m = re.search(r"/products/([^/?#]+)", url)
    if not m:
        return None
    handle = m.group(1)
    base = re.match(r"(https?://[^/]+)", url)
    if not base:
        return None
    base_url = base.group(1)
    session = _session()
    try:
        r = session.get(f"{base_url}/products/{handle}.js", timeout=25)
        if r.status_code != 200:
            return None
        data = r.json()
    except Exception as e:
        logger.debug("Shopify product.js failed %s: %s", url, e)
        return None

    title = data.get("title", "")
    if not title:
        return None

    variants = data.get("variants") or []
    chosen = _pick_variant(variants, match_listing)
    price = _shopify_price(chosen.get("price")) if chosen else 0.0
    compare = chosen.get("compare_at_price") if chosen else None
    mrp = _shopify_price(compare) if compare else price

    specs_parts: list[str] = [title]
    if chosen:
        for key in ("title", "option1", "option2", "option3"):
            val = chosen.get(key, "")
            if val and val != "Default Title":
                specs_parts.append(str(val))

    raw_images = data.get("images", [])[:5]
    images = []
    for img in raw_images:
        if isinstance(img, str):
            images.append(img)
        elif isinstance(img, dict):
            images.append(img.get("src", ""))
    description = re.sub(r"<[^>]+>", " ", data.get("description", "") or "")[:3000]

    listing = ProductListing(
        name=title,
        price=price,
        mrp=mrp,
        platform=platform_id,
        brand=brand_name,
        category=category,
        url=url.split("?")[0],
        product_id=str(data.get("id", "")),
        description=description,
        images=images,
        is_official=True,
        metadata={
            "source": "brand_shopify_api",
            "is_brand_official": True,
            "specs_text": " ".join(specs_parts),
            "raw_title": title,
        },
    )
    return enrich_listing_pack_size(listing, url)
