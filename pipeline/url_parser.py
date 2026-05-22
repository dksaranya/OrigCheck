"""Parse product URLs to platform / brand scrapers."""

from __future__ import annotations

import re
from urllib.parse import urlparse

from config.config_loader import get_all_brands, get_all_platforms, get_brand

# Host fragment → platform id
PLATFORM_HOSTS: dict[str, str] = {
    "amazon.in": "amazon",
    "www.amazon.in": "amazon",
    "flipkart.com": "flipkart",
    "www.flipkart.com": "flipkart",
    "nykaa.com": "nykaa",
    "www.nykaa.com": "nykaa",
    "meesho.com": "meesho",
    "www.meesho.com": "meesho",
    "myntra.com": "myntra",
    "www.myntra.com": "myntra",
    "ajio.com": "ajio",
    "www.ajio.com": "ajio",
    "snapdeal.com": "snapdeal",
    "www.snapdeal.com": "snapdeal",
    "tatacliq.com": "tatacliq",
    "www.tatacliq.com": "tatacliq",
    "jiomart.com": "jiomart",
    "www.jiomart.com": "jiomart",
    "blinkit.com": "blinkit",
    "www.blinkit.com": "blinkit",
    "zeptonow.com": "zepto",
    "www.zeptonow.com": "zepto",
    "zepto.com": "zepto",
    "www.zepto.com": "zepto",
}


def _normalize_host(url: str) -> str:
    parsed = urlparse(url.strip())
    if not parsed.scheme:
        url = "https://" + url.strip()
        parsed = urlparse(url)
    return parsed.netloc.lower(), url


def detect_platform_from_url(url: str) -> str | None:
    host, _ = _normalize_host(url)
    if host in PLATFORM_HOSTS:
        return PLATFORM_HOSTS[host]
    for fragment, pid in PLATFORM_HOSTS.items():
        if fragment in host:
            return pid
    return None


def detect_brand_from_url(url: str) -> str | None:
    host, _ = _normalize_host(url)
    for brand_id, brand in get_all_brands().items():
        official = brand.get("official_url", "")
        if not official:
            continue
        brand_host = urlparse(official).netloc.lower().replace("www.", "")
        url_host = host.replace("www.", "")
        if brand_host and (brand_host in url_host or url_host in brand_host):
            return brand_id
    return None


def is_valid_product_url(url: str) -> bool:
    if not url or len(url) < 12:
        return False
    _, normalized = _normalize_host(url)
    if detect_platform_from_url(normalized) or detect_brand_from_url(normalized):
        return True
    # Allow any https URL with path (user may paste brand site product)
    parsed = urlparse(normalized)
    return parsed.scheme in ("http", "https") and len(parsed.path) > 1


def parse_product_url(url: str) -> dict:
    """
    Resolve URL to scrape target.

    Returns:
        url, platform_id, brand_id, source_type ('platform' | 'brand_official' | 'unknown')
    """
    host, normalized = _normalize_host(url)
    platform_id = detect_platform_from_url(normalized)
    brand_id = detect_brand_from_url(normalized)

    if brand_id and not platform_id:
        return {
            "url": normalized,
            "host": host,
            "platform_id": f"official_{brand_id}",
            "brand_id": brand_id,
            "source_type": "brand_official",
        }

    if platform_id:
        return {
            "url": normalized,
            "host": host,
            "platform_id": platform_id,
            "brand_id": brand_id,
            "source_type": "platform",
        }

    return {
        "url": normalized,
        "host": host,
        "platform_id": platform_id,
        "brand_id": brand_id,
        "source_type": "unknown" if not platform_id else "platform",
    }


def build_search_query_from_name(name: str, max_words: int = 8) -> str:
    """Compact product name for cross-platform search."""
    cleaned = re.sub(r"\s+", " ", name).strip()
    words = cleaned.split()
    if len(words) <= max_words:
        return cleaned
    return " ".join(words[:max_words])
