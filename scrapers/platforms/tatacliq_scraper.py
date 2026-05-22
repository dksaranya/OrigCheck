"""Tata CLiQ scraper."""

from __future__ import annotations

from playwright.async_api import Page

from scrapers.base_scraper import PlatformScraper
from scrapers.platform_utils import generic_search_extract, get_page_html, make_listing
from origcheck.types import ProductListing


class TataCliqScraper(PlatformScraper):
    async def extract_search_results(self, page: Page, query: str, limit: int = 10) -> list[ProductListing]:
        return await generic_search_extract(
            self, page, query, limit,
            card_selector=".ProductModule, [class*='ProductGrid'] > div",
            name_selector="h3, .ProductDescription__name",
            price_selector=".ProductDescription__price, [class*='price']",
            link_selector="a[href]",
        )

    async def extract_product_data(self, page: Page, url: str) -> ProductListing | None:
        soup = await get_page_html(page)
        title = soup.select_one("h1, .ProductDetailsMainCard__productName")
        price = soup.select_one(".ProductDetailsMainCard__price, [class*='sellingPrice']")
        return make_listing(
            self.platform_id, self.category,
            title.get_text(strip=True) if title else "",
            self.parse_price(price.get_text() if price else ""),
            url,
        )
