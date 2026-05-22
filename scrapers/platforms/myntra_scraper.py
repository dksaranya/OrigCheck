"""Myntra scraper."""

from __future__ import annotations

from playwright.async_api import Page

from scrapers.base_scraper import PlatformScraper
from scrapers.platform_utils import get_page_html, make_listing
from origcheck.types import ProductListing


class MyntraScraper(PlatformScraper):
    async def extract_search_results(self, page: Page, query: str, limit: int = 10) -> list[ProductListing]:
        soup = await get_page_html(page)
        results = []
        for card in soup.select("li.product-base, .product-base")[:limit]:
            title_el = card.select_one(".product-brand, .product-product")
            price_el = card.select_one(".product-price, .product-discountedPrice")
            link_el = card.select_one("a[href]")
            if not title_el:
                continue
            brand = card.select_one(".product-brand")
            product = card.select_one(".product-product")
            name = f"{brand.get_text(strip=True)} {product.get_text(strip=True)}" if brand and product else title_el.get_text(strip=True)
            href = link_el["href"] if link_el and link_el.get("href") else ""
            if href.startswith("/"):
                href = self.base_url + href
            listing = make_listing(
                self.platform_id,
                self.category,
                name,
                self.parse_price(price_el.get_text() if price_el else ""),
                href,
            )
            if listing:
                results.append(listing)
        return results

    async def extract_product_data(self, page: Page, url: str) -> ProductListing | None:
        soup = await get_page_html(page)
        brand = soup.select_one("h1 .pdp-title, .pdp-name")
        price = soup.select_one(".pdp-price strong, .pdp-discount-container")
        desc = soup.select_one(".pdp-product-description-content")
        images = [img.get("src", "") for img in soup.select(".image-grid-image img")[:5]]
        return make_listing(
            self.platform_id,
            self.category,
            brand.get_text(strip=True) if brand else "",
            self.parse_price(price.get_text() if price else ""),
            url,
            description=desc.get_text(strip=True) if desc else "",
            images=images,
        )
