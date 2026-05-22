"""Base brand official site scraper."""

from __future__ import annotations

from playwright.async_api import Page

from scrapers.base_scraper import BrandScraper
from scrapers.platform_utils import get_page_html, make_listing
from origcheck.types import ProductListing


class BaseBrandScraper(BrandScraper):
    """Default extraction for brand official product pages."""

    product_card_selector: str = ".product-card, .product-item, [class*='ProductCard']"
    product_name_selector: str = "h1, .product-title, .product-name"
    product_price_selector: str = ".price, .product-price, [class*='price']"
    ingredients_selector: str = ".ingredients, [data-ingredients], #ingredients"

    async def extract_search_results(self, page: Page, query: str, limit: int = 10) -> list[ProductListing]:
        soup = await get_page_html(page)
        results = []
        for card in soup.select(self.product_card_selector)[:limit]:
            name_el = card.select_one("a, h2, h3, .product-name")
            price_el = card.select_one(self.product_price_selector)
            link_el = card.select_one("a[href]")
            if not name_el:
                continue
            href = link_el["href"] if link_el and link_el.get("href") else ""
            if href.startswith("/"):
                href = self.base_url.rstrip("/") + href
            listing = make_listing(
                self.platform_id,
                self.category,
                name_el.get_text(strip=True),
                self.parse_price(price_el.get_text() if price_el else ""),
                href,
                brand=self.brand_name,
                is_official=True,
            )
            if listing:
                results.append(listing)
        return results

    async def extract_product_data(self, page: Page, url: str) -> ProductListing | None:
        soup = await get_page_html(page)
        title = soup.select_one(self.product_name_selector)
        price = soup.select_one(self.product_price_selector)
        ingredients = soup.select_one(self.ingredients_selector)
        desc = soup.select_one(".description, .product-description, #description")
        images = [img.get("src", "") for img in soup.select(".product-image img, img[src*='product']")[:5]]
        mrp_el = soup.select_one(".mrp, [class*='MRP'], .was-price")
        return ProductListing(
            name=title.get_text(strip=True) if title else "",
            price=self.parse_price(price.get_text() if price else "") or 0,
            mrp=self.parse_price(mrp_el.get_text() if mrp_el else ""),
            platform=self.platform_id,
            brand=self.brand_name,
            category=self.category,
            url=url,
            ingredients=ingredients.get_text(strip=True) if ingredients else "",
            description=desc.get_text(strip=True) if desc else "",
            images=images,
            is_official=True,
        )
