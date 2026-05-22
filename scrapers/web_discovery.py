"""Discover product listings across Indian e-commerce via web search (DuckDuckGo).

Instead of scraping each marketplace search page (often blocked), we search the open
web for product pages on Flipkart, Amazon, Nykaa, Meesho, Tata CLiQ, JioMart, etc.
This mirrors what a user sees when searching in Chrome / Google Shopping.
"""

from __future__ import annotations

import logging
import re
from urllib.parse import parse_qs, unquote, urlparse

from bs4 import BeautifulSoup

from pipeline.url_parser import detect_platform_from_url
from origcheck.types import ProductListing

logger = logging.getLogger(__name__)

PLATFORM_HOSTS = (
    "flipkart.com",
    "amazon.in",
    "nykaa.com",
    "meesho.com",
    "tatacliq.com",
    "jiomart.com",
    "myntra.com",
    "snapdeal.com",
    "blinkit.com",
    "zeptonow.com",
    "zepto.com",
)

PRODUCT_PATH_HINTS = ("/p/", "/dp/", "/p-", "/product/", "/products/")


def _session():
    from curl_cffi import requests
    return requests.Session(impersonate="chrome120")


def _unwrap_ddg_href(href: str) -> str:
    if "uddg=" in href:
        qs = parse_qs(urlparse(href).query)
        if "uddg" in qs:
            return unquote(qs["uddg"][0])
    return href


def _is_product_url(url: str) -> bool:
    if not any(h in url for h in PLATFORM_HOSTS):
        return False
    return any(hint in url for hint in PRODUCT_PATH_HINTS)


def _search_ddg(query: str) -> list[dict]:
    session = _session()
    try:
        r = session.get(
            "https://html.duckduckgo.com/html/",
            params={"q": query},
            timeout=30,
            headers={"Accept-Language": "en-IN,en;q=0.9"},
        )
        if r.status_code != 200:
            return []
    except Exception as e:
        logger.warning("Web discovery search failed: %s", e)
        return []

    soup = BeautifulSoup(r.text, "html.parser")
    hits: list[dict] = []
    for block in soup.select(".result, .web-result"):
        a = block.select_one("a.result__a")
        if not a:
            continue
        href = _unwrap_ddg_href(a.get("href", ""))
        if not _is_product_url(href):
            continue
        title = a.get_text(strip=True)
        snippet_el = block.select_one(".result__snippet")
        snippet = snippet_el.get_text(strip=True) if snippet_el else ""
        platform = detect_platform_from_url(href) or "unknown"
        hits.append({
            "title": title,
            "url": href.split("?")[0] if "flipkart" in href else href,
            "snippet": snippet,
            "platform": platform,
        })
    return hits


def _search_bing(query: str) -> list[dict]:
    session = _session()
    try:
        r = session.get(
            "https://www.bing.com/search",
            params={"q": query, "cc": "in"},
            timeout=30,
            headers={"Accept-Language": "en-IN,en;q=0.9"},
        )
        if r.status_code != 200:
            return []
    except Exception as e:
        logger.debug("Bing search failed: %s", e)
        return []

    soup = BeautifulSoup(r.text, "html.parser")
    hits: list[dict] = []
    for block in soup.select("li.b_algo"):
        a = block.select_one("h2 a")
        if not a:
            continue
        href = a.get("href", "")
        if not _is_product_url(href):
            continue
        snippet_el = block.select_one(".b_caption p, p")
        hits.append({
            "title": a.get_text(strip=True),
            "url": href,
            "snippet": snippet_el.get_text(strip=True) if snippet_el else "",
            "platform": detect_platform_from_url(href) or "unknown",
        })
    return hits


def discover_product_urls(query: str, limit: int = 12) -> list[dict]:
    """Return unique product page URLs from web search."""
    queries = [
        query,
        f"{query} buy online india",
        f"{query} site:flipkart.com OR site:amazon.in OR site:nykaa.com",
        f"{query} site:meesho.com",
        f"{query} site:tatacliq.com",
        f"{query} site:jiomart.com",
    ]
    seen: set[str] = set()
    results: list[dict] = []

    def add_hits(hits: list[dict]) -> None:
        nonlocal results
        for hit in hits:
            url = hit["url"]
            key = url.lower().split("?")[0]
            if key in seen:
                continue
            seen.add(key)
            results.append(hit)
            if len(results) >= limit:
                return

    for q in queries:
        if len(results) >= limit:
            break
        add_hits(_search_ddg(q))
        if len(results) < limit // 2:
            add_hits(_search_bing(q))

    return results[:limit]


def discover_listings(query: str, limit: int = 10, category: str = "") -> list[ProductListing]:
    """Lightweight listings from web search snippets (title + URL, price often unknown)."""
    listings: list[ProductListing] = []
    for hit in discover_product_urls(query, limit):
        price = 0.0
        m = re.search(r"₹\s*([\d,]+)|Rs\.?\s*([\d,]+)", hit.get("snippet", ""))
        if m:
            raw = (m.group(1) or m.group(2) or "").replace(",", "")
            try:
                price = float(raw)
            except ValueError:
                pass
        listings.append(ProductListing(
            name=hit["title"],
            price=price,
            platform=hit["platform"],
            category=category,
            url=hit["url"],
            description=hit.get("snippet", ""),
            metadata={
                "source": "web_discovery",
                "search_snapshot": True,
                "discovery_query": query,
            },
        ))
    return listings
