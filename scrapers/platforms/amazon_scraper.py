"""Amazon India scraper."""

from __future__ import annotations

import re

from playwright.async_api import Page

from scrapers.base_scraper import PlatformScraper
from scrapers.platform_utils import get_page_html, make_listing
from origcheck.types import ProductListing


class AmazonScraper(PlatformScraper):
    async def extract_search_results(self, page: Page, query: str, limit: int = 10) -> list[ProductListing]:
        soup = await get_page_html(page)
        results = []
        cards = (
            soup.select('[data-component-type="s-search-result"]')
            or soup.select(".s-result-item[data-asin]")
            or soup.select("[data-asin]")
        )
        for card in cards[: limit * 2]:
            asin = card.get("data-asin", "")
            if not asin or len(asin) < 5:
                continue
            title_el = (
                card.select_one("h2 a span")
                or card.select_one("h2 span")
                or card.select_one(".a-text-normal")
            )
            price_el = (
                card.select_one(".a-price .a-offscreen")
                or card.select_one(".a-price-whole")
            )
            link_el = card.select_one("h2 a, a.a-link-normal")
            rating_el = card.select_one(".a-icon-alt")
            reviews_el = card.select_one('span[aria-label*="stars"] + span, .a-size-base.s-underline-text')
            if not title_el:
                continue
            href = link_el["href"] if link_el and link_el.get("href") else f"{self.base_url}/dp/{asin}"
            if href.startswith("/"):
                href = self.base_url + href
            price_text = price_el.get_text() if price_el else ""
            listing = make_listing(
                self.platform_id,
                self.category,
                title_el.get_text(strip=True),
                self.parse_price(price_text),
                href,
                product_id=asin,
                seller_rating=self._parse_rating(rating_el.get_text() if rating_el else ""),
                review_count=self._parse_reviews(reviews_el.get_text() if reviews_el else ""),
            )
            if listing:
                results.append(listing)
            if len(results) >= limit:
                break
        return results

    @staticmethod
    def _parse_rating(text: str) -> float | None:
        m = re.search(r"([\d.]+)\s*out of", text)
        return float(m.group(1)) if m else None

    @staticmethod
    def _parse_reviews(text: str) -> int | None:
        m = re.search(r"([\d,]+)", text.replace(",", ""))
        return int(m.group(1)) if m else None

    async def extract_product_data(self, page: Page, url: str) -> ProductListing | None:
        soup = await get_page_html(page)
        title = soup.select_one("#productTitle")
        price = soup.select_one(".a-price .a-offscreen") or soup.select_one("#priceblock_ourprice")
        seller = soup.select_one("#sellerProfileTriggerId, #bylineInfo")
        desc = soup.select_one("#productDescription, #feature-bullets")
        images = [img.get("src", "") for img in soup.select("#altImages img, #landingImage")[:5] if img.get("src")]
        asin_match = re.search(r"/dp/([A-Z0-9]{10})", url)
        return make_listing(
            self.platform_id,
            self.category,
            title.get_text(strip=True) if title else "",
            self.parse_price(price.get_text() if price else ""),
            url,
            product_id=asin_match.group(1) if asin_match else "",
            seller_name=seller.get_text(strip=True) if seller else "",
            description=desc.get_text(strip=True) if desc else "",
            images=images,
        )
