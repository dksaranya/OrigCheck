"""Shared extraction helpers for platform scrapers."""

from __future__ import annotations

import re
from typing import Any

from bs4 import BeautifulSoup
from playwright.async_api import Page

from scrapers.base_scraper import BaseScraper
from origcheck.types import ProductListing


async def get_page_html(page: Page) -> BeautifulSoup:
    content = await page.content()
    return BeautifulSoup(content, "html.parser")


def extract_links(soup: BeautifulSoup, selector: str, base_url: str, limit: int = 10) -> list[str]:
    links = []
    for el in soup.select(selector)[: limit * 2]:
        href = el.get("href", "")
        if not href or href == "#":
            continue
        if href.startswith("/"):
            href = base_url.rstrip("/") + href
        if href.startswith("http") and href not in links:
            links.append(href)
        if len(links) >= limit:
            break
    return links


def make_listing(
    platform: str,
    category: str,
    name: str,
    price: float | None,
    url: str,
    **kwargs: Any,
) -> ProductListing | None:
    if not name or not name.strip():
        return None
    resolved_price = price if price is not None else 0.0
    return ProductListing(
        name=name.strip(),
        price=resolved_price,
        platform=platform,
        category=category,
        url=url,
        **kwargs,
    )


async def generic_search_extract(
    scraper: BaseScraper,
    page: Page,
    query: str,
    limit: int,
    card_selector: str,
    name_selector: str,
    price_selector: str,
    link_selector: str | None = None,
) -> list[ProductListing]:
    """Fallback search extraction using CSS selectors."""
    soup = await get_page_html(page)
    results = []
    for card in soup.select(card_selector)[:limit]:
        name_el = card.select_one(name_selector)
        price_el = card.select_one(price_selector)
        link_el = card.select_one(link_selector or name_selector)
        if not name_el:
            continue
        name = name_el.get_text(strip=True)
        price = scraper.parse_price(price_el.get_text() if price_el else "")
        href = ""
        if link_el and link_el.get("href"):
            href = link_el["href"]
            if href.startswith("/"):
                href = scraper.base_url.rstrip("/") + href
        listing = make_listing(scraper.platform_id, scraper.category, name, price, href)
        if listing:
            results.append(listing)
    return results
