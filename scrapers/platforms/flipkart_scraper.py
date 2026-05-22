"""Flipkart scraper."""

from __future__ import annotations

import re

from playwright.async_api import Page

from scrapers.base_scraper import PlatformScraper
from scrapers.platform_utils import get_page_html, make_listing
from origcheck.types import ProductListing


class FlipkartScraper(PlatformScraper):
    async def extract_search_results(self, page: Page, query: str, limit: int = 10) -> list[ProductListing]:
        soup = await get_page_html(page)
        results = []
        for card in soup.select("div[data-id], ._1AtVbE, .cPHDOP")[:limit]:
            title_el = card.select_one("a[title], .KzDlHZ, ._4rR01T, .wjcEIp")
            price_el = card.select_one("._30jeq3, .Nx9bqj")
            link_el = card.select_one("a[href*='/p/']")
            if not title_el:
                continue
            name = title_el.get("title") or title_el.get_text(strip=True)
            href = link_el["href"] if link_el and link_el.get("href") else ""
            if href.startswith("/"):
                href = self.base_url + href
            pid_match = re.search(r"pid=([^&]+)", href)
            listing = make_listing(
                self.platform_id,
                self.category,
                name,
                self.parse_price(price_el.get_text() if price_el else ""),
                href,
                product_id=pid_match.group(1) if pid_match else "",
            )
            if listing:
                results.append(listing)
        return results

    async def extract_product_data(self, page: Page, url: str) -> ProductListing | None:
        soup = await get_page_html(page)
        title = soup.select_one(".B_NuCI, span.VU-ZEz")
        price = soup.select_one("._30jeq3, .Nx9bqj")
        seller = soup.select_one("#sellerName")
        desc = soup.select_one("div._1mXcCf")
        images = [img.get("src", "") for img in soup.select("img._396cs4")[:5]]
        return make_listing(
            self.platform_id,
            self.category,
            title.get_text(strip=True) if title else "",
            self.parse_price(price.get_text() if price else ""),
            url,
            seller_name=seller.get_text(strip=True) if seller else "",
            description=desc.get_text(strip=True) if desc else "",
            images=images,
        )
