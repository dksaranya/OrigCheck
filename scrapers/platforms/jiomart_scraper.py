"""JioMart scraper."""

from __future__ import annotations

from playwright.async_api import Page

from scrapers.base_scraper import PlatformScraper
from scrapers.platform_utils import generic_search_extract, get_page_html, make_listing
from origcheck.types import ProductListing


class JioMartScraper(PlatformScraper):
    async def extract_search_results(self, page: Page, query: str, limit: int = 10) -> list[ProductListing]:
        return await generic_search_extract(
            self, page, query, limit,
            card_selector=".plp-product-list, [class*='product-card']",
            name_selector=".plp-card-details-name, [class*='product-name']",
            price_selector=".plp-card-details-price, [class*='price']",
            link_selector="a[href]",
        )

    async def extract_product_data(self, page: Page, url: str) -> ProductListing | None:
        soup = await get_page_html(page)
        title = soup.select_one("h1, .product-header-name")
        price = soup.select_one(".product-price, [class*='final-price']")
        return make_listing(
            self.platform_id, self.category,
            title.get_text(strip=True) if title else "",
            self.parse_price(price.get_text() if price else ""),
            url,
        )
