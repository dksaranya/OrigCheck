"""Fetch and parse product detail pages via HTTP (curl_cffi)."""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from bs4 import BeautifulSoup

from pipeline.product_variant import enrich_listing_pack_size
from pipeline.url_parser import detect_platform_from_url
from scrapers.http_fetcher import fetch_html, slug_to_product_name
from origcheck.types import ProductListing

logger = logging.getLogger(__name__)


def _parse_price(text: str) -> float:
    if not text:
        return 0.0
    cleaned = re.sub(r"[^\d.]", "", text.replace(",", ""))
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def _json_ld_product(soup: BeautifulSoup) -> dict[str, Any] | None:
    for script in soup.select('script[type="application/ld+json"]'):
        raw = script.string or script.get_text()
        if not raw:
            continue
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue
        items = data if isinstance(data, list) else [data]
        for item in items:
            if not isinstance(item, dict):
                continue
            t = item.get("@type", "")
            if t == "Product" or (isinstance(t, list) and "Product" in t):
                return item
            if "@graph" in item:
                for g in item["@graph"]:
                    if isinstance(g, dict) and g.get("@type") == "Product":
                        return g
    return None


def _images_from_ld(product: dict) -> list[str]:
    img = product.get("image")
    if isinstance(img, str):
        return [img]
    if isinstance(img, list):
        return [i if isinstance(i, str) else i.get("url", "") for i in img][:5]
    if isinstance(img, dict):
        return [img.get("url", "")]
    return []


def _price_from_ld(product: dict) -> tuple[float, float | None]:
    offers = product.get("offers")
    if isinstance(offers, list):
        offers = offers[0] if offers else {}
    if not isinstance(offers, dict):
        offers = {}
    price = offers.get("price") or offers.get("lowPrice") or product.get("price")
    high = offers.get("highPrice")
    try:
        p = float(price) if price else 0.0
    except (TypeError, ValueError):
        p = 0.0
    try:
        mrp = float(high) if high else None
    except (TypeError, ValueError):
        mrp = None
    return p, mrp


def _parse_amazon(html: str, url: str, category: str) -> ProductListing | None:
    soup = BeautifulSoup(html, "html.parser")
    title_el = soup.select_one("#productTitle")
    title = title_el.get_text(strip=True) if title_el else ""
    if not title:
        m = re.search(r'"title"\s*:\s*"([^"]{10,300})"', html)
        title = m.group(1) if m else ""

    price = 0.0
    price_el = soup.select_one(".a-price .a-offscreen, #priceblock_ourprice, .priceToPay .a-offscreen")
    if price_el:
        price = _parse_price(price_el.get_text())
    if not price:
        for pat in [
            r'"priceAmount"\s*:\s*([\d.]+)',
            r'"price"\s*:\s*"([\d.]+)"',
            r'"landingPriceAmount"\s*:\s*([\d.]+)',
        ]:
            m = re.search(pat, html)
            if m:
                price = float(m.group(1))
                break

    seller_el = soup.select_one("#sellerProfileTriggerId, #bylineInfo")
    desc_el = soup.select_one("#productDescription, #feature-bullets")
    images = [
        img.get("src", "")
        for img in soup.select("#landingImage, #imgBlkFront, #altImages img")
        if img.get("src")
    ][:5]
    asin_m = re.search(r"/dp/([A-Z0-9]{10})", url)

    ld = _json_ld_product(soup)
    if ld and not title:
        title = ld.get("name", "")
    if ld and not price:
        price, _ = _price_from_ld(ld)
    if ld and not images:
        images = _images_from_ld(ld)

    if not title:
        return None

    from scrapers.page_specs import extract_specs_blob

    specs = extract_specs_blob(html)
    meta: dict = {"source": "http_product"}
    if specs:
        meta["specs_text"] = specs

    listing = ProductListing(
        name=title,
        price=price,
        mrp=price or None,
        platform="amazon",
        category=category,
        url=url,
        product_id=asin_m.group(1) if asin_m else "",
        seller_name=seller_el.get_text(strip=True) if seller_el else "",
        description=desc_el.get_text(strip=True) if desc_el else (ld or {}).get("description", ""),
        images=images,
        metadata=meta,
    )
    return enrich_listing_pack_size(listing, url)


def _parse_flipkart(html: str, url: str, category: str) -> ProductListing | None:
    soup = BeautifulSoup(html, "html.parser")
    title_el = soup.select_one(".B_NuCI, span.VU-ZEz, h1 span")
    title = title_el.get_text(strip=True) if title_el else ""
    price = 0.0
    for sel in (".Nx9bqj", "._30jeq3", ".hZ3P6w", "[class*='hZ3P']"):
        pe = soup.select_one(sel)
        if pe:
            price = _parse_price(pe.get_text())
            if price:
                break
    if not price:
        m = re.search(r'class="Nx9bqj[^"]*"[^>]*>([^<]+)', html)
        if m:
            price = _parse_price(m.group(1))

    seller_el = soup.select_one("#sellerName, a[href*='seller']")
    desc_el = soup.select_one("div._1mXcCf, [class*='description']")
    images = [img.get("src", "") for img in soup.select("img._396cs4, img[src*='flixcart']") if img.get("src")][:5]
    pid_m = re.search(r"pid=([^&]+)", url)

    ld = _json_ld_product(soup)
    if ld and not title:
        title = ld.get("name", "")
    if ld and not price:
        price, mrp_ld = _price_from_ld(ld)
    else:
        mrp_ld = None
    if ld and not images:
        images = _images_from_ld(ld)

    if not title:
        title = slug_to_product_name(url)
    if not title or len(title) < 5:
        return None

    from scrapers.page_specs import extract_specs_blob, extract_flipkart_pack_size

    specs = extract_specs_blob(html)
    meta: dict = {"source": "http_product"}
    if specs:
        meta["specs_text"] = specs

    listing = ProductListing(
        name=title,
        price=price,
        mrp=mrp_ld or (price if price else None),
        platform="flipkart",
        category=category,
        url=url,
        product_id=pid_m.group(1) if pid_m else "",
        seller_name=seller_el.get_text(strip=True) if seller_el else "",
        description=desc_el.get_text(strip=True) if desc_el else "",
        images=images,
        metadata=meta,
    )
    fk_pack = extract_flipkart_pack_size(html, title, url)
    if fk_pack:
        listing.metadata["pack_size_value"] = fk_pack[0]
        listing.metadata["pack_size_unit"] = fk_pack[1]
        listing.metadata["pack_size"] = fk_pack[2]
        listing.metadata["pack_size_source"] = "flipkart_variant"
    return enrich_listing_pack_size(listing, url)


def _parse_generic(html: str, url: str, platform: str, category: str) -> ProductListing | None:
    soup = BeautifulSoup(html, "html.parser")
    ld = _json_ld_product(soup)
    title = ""
    price = 0.0
    mrp = None
    images: list[str] = []
    description = ""

    if ld:
        title = ld.get("name", "")
        price, mrp = _price_from_ld(ld)
        images = _images_from_ld(ld)
        description = ld.get("description", "") or ""

    if not title:
        og = soup.select_one('meta[property="og:title"]')
        if og:
            title = og.get("content", "")
    if not title:
        t = soup.select_one("title")
        title = t.get_text(strip=True).split("|")[0].strip() if t else ""

    if not price:
        ogp = soup.select_one('meta[property="product:price:amount"]')
        if ogp:
            price = _parse_price(ogp.get("content", ""))

    if not images:
        ogi = soup.select_one('meta[property="og:image"]')
        if ogi and ogi.get("content"):
            images = [ogi["content"]]

    if not title:
        title = slug_to_product_name(url)
    if not title or len(title) < 5:
        return None

    from scrapers.page_specs import extract_specs_blob

    specs = extract_specs_blob(html)
    meta: dict = {"source": "http_product"}
    if specs:
        meta["specs_text"] = specs

    listing = ProductListing(
        name=title[:300],
        price=price,
        mrp=mrp,
        platform=platform,
        category=category,
        url=url,
        description=description[:2000],
        images=images[:5],
        metadata=meta,
    )
    return enrich_listing_pack_size(listing, url)


def fetch_product_page(url: str, platform: str = "", category: str = "") -> ProductListing | None:
    """Fetch a product URL and parse listing fields."""
    platform = platform or detect_platform_from_url(url) or "unknown"
    referers = {
        "amazon": "https://www.amazon.in/",
        "flipkart": "https://www.flipkart.com/",
        "nykaa": "https://www.nykaa.com/",
        "meesho": "https://www.meesho.com/",
        "tatacliq": "https://www.tatacliq.com/",
        "jiomart": "https://www.jiomart.com/",
        "blinkit": "https://blinkit.com/",
        "zepto": "https://www.zeptonow.com/",
    }
    status, html = fetch_html(url, referer=referers.get(platform))
    if status != 200 or len(html) < 2000:
        return None

    try:
        if platform == "amazon":
            return _parse_amazon(html, url, category)
        if platform == "flipkart":
            return _parse_flipkart(html, url, category)
        return _parse_generic(html, url, platform, category)
    except Exception as e:
        logger.warning("http_product parse failed %s: %s", url, e)
        return None
