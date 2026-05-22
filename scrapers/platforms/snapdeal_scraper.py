"""Snapdeal scraper."""

from __future__ import annotations

from playwright.async_api import Page

from scrapers.base_scraper import PlatformScraper
from scrapers.platform_utils import generic_search_extract, get_page_html, make_listing
from origcheck.types import ProductListing


class SnapdealScraper(PlatformScraper):
    async def extract_search_results(self, page: Page, query: str, limit: int = 10) -> list[ProductListing]:
        return await generic_search_extract(
            self, page, query, limit,
            card_selector=".product-tuple-listing, [snapcodetype='P']",
            name_selector=".product-title, .product-desc",
            price_selector=".product-price, .lfloat.product-price",
            link_selector="a[href*='snapdeal.com']",
        )

    async def extract_product_data(self, page: Page, url: str) -> ProductListing | None:
        soup = await get_page_html(page)
        title = soup.select_one("h1[itemprop='name'], .pdp-e-i-head")
        price = soup.select_one(".payBlkBig, .lfloat.product-price")
        return make_listing(
            self.platform_id, self.category,
            title.get_text(strip=True) if title else "",
            self.parse_price(price.get_text() if price else ""),
            url,
        )
