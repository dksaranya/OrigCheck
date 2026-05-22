"""Meesho scraper — React-rendered, requires network idle."""

from __future__ import annotations

from playwright.async_api import Page

from scrapers.base_scraper import PlatformScraper
from scrapers.platform_utils import get_page_html, make_listing
from origcheck.types import ProductListing


class MeeshoScraper(PlatformScraper):
    async def extract_search_results(self, page: Page, query: str, limit: int = 10) -> list[ProductListing]:
        await page.wait_for_timeout(3000)
        soup = await get_page_html(page)
        results = []
        for card in soup.select("[class*='ProductCard'], [class*='Card']")[:limit]:
            title_el = card.select_one("p, h2, [class*='title'], [class*='Title']")
            price_el = card.select_one("[class*='Price'], [class*='price']")
            link_el = card.select_one("a[href]")
            if not title_el:
                continue
            href = link_el["href"] if link_el and link_el.get("href") else ""
            if href.startswith("/"):
                href = self.base_url + href
            listing = make_listing(
                self.platform_id,
                self.category,
                title_el.get_text(strip=True),
                self.parse_price(price_el.get_text() if price_el else ""),
                href,
            )
            if listing:
                results.append(listing)
        return results

    async def extract_product_data(self, page: Page, url: str) -> ProductListing | None:
        await page.wait_for_timeout(3000)
        soup = await get_page_html(page)
        title = soup.select_one("h1, [class*='ProductTitle']")
        price = soup.select_one("[class*='SellingPrice'], [class*='price']")
        desc = soup.select_one("[class*='Description']")
        images = [img.get("src", "") for img in soup.select("img[src*='images']")[:5]]
        return make_listing(
            self.platform_id,
            self.category,
            title.get_text(strip=True) if title else "",
            self.parse_price(price.get_text() if price else ""),
            url,
            description=desc.get_text(strip=True) if desc else "",
            images=images,
        )
