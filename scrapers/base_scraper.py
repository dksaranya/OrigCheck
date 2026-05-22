"""Abstract base scraper — Playwright, rate limiting, retries, standard output."""

from __future__ import annotations

import asyncio
import logging
import random
import re
from abc import ABC, abstractmethod
from datetime import datetime
from typing import TYPE_CHECKING, Any
from urllib.parse import quote_plus

if TYPE_CHECKING:
    from playwright.async_api import Browser, Page

from config.settings import get_settings
from origcheck.types import ProductListing

logger = logging.getLogger(__name__)

_playwright = None


async def _get_playwright():
    global _playwright
    if _playwright is None:
        from playwright.async_api import async_playwright
        _playwright = await async_playwright().start()
    return _playwright

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:123.0) Gecko/20100101 Firefox/123.0",
]


class BaseScraper(ABC):
    platform_id: str = ""
    base_url: str = ""
    search_url_template: str = ""

    def __init__(self) -> None:
        self.settings = get_settings()
        self._browser = None

    def build_search_url(self, query: str) -> str:
        encoded = quote_plus(query)
        return self.search_url_template.format(query=encoded)

    async def _random_delay(self) -> None:
        delay = random.uniform(self.settings.scrape_min_delay, self.settings.scrape_max_delay)
        await asyncio.sleep(delay)

    async def _launch_browser(self) -> Browser:
        if self._browser:
            return self._browser
        pw = await _get_playwright()
        self._browser = await pw.chromium.launch(
            headless=self.settings.scrape_headless,
            args=[
                "--disable-http2",
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
            ],
        )
        return self._browser

    async def close(self) -> None:
        if self._browser:
            await self._browser.close()
            self._browser = None

    async def _new_page(self) -> Page:
        browser = await self._launch_browser()
        context = await browser.new_context(user_agent=random.choice(USER_AGENTS))
        page = await context.new_page()
        return page

    async def save_screenshot(self, page: Page, name: str) -> str:
        path = self.settings.screenshots_dir / f"{self.platform_id}_{name}_{datetime.utcnow():%Y%m%d%H%M%S}.png"
        await page.screenshot(path=str(path))
        return str(path)

    @staticmethod
    def parse_price(text: str) -> float | None:
        if not text:
            return None
        cleaned = re.sub(r"[^\d.]", "", text.replace(",", ""))
        try:
            return float(cleaned)
        except ValueError:
            return None

    async def fetch_with_retry(self, page: Page, url: str) -> bool:
        for attempt in range(self.settings.scrape_max_retries):
            try:
                await self._random_delay()
                response = await page.goto(url, wait_until="domcontentloaded", timeout=60000)
                if response and response.ok:
                    return True
                if response and response.status in (403, 429, 503):
                    await asyncio.sleep(3 * (attempt + 1))
            except Exception as e:
                logger.warning("%s attempt %d failed: %s", self.platform_id, attempt + 1, e)
                await asyncio.sleep(2 ** attempt)
        return False

    async def _dismiss_popups(self, page: Page) -> None:
        """Close common Indian e-commerce overlays."""
        selectors = [
            "button:has-text('✕')",
            "[aria-label='Close']",
            ".close",
            "#wzrk-cancel",
            "span[data-action='close']",
        ]
        for sel in selectors:
            try:
                btn = page.locator(sel).first
                if await btn.is_visible(timeout=1000):
                    await btn.click(timeout=2000)
            except Exception:
                pass

    @abstractmethod
    async def extract_search_results(self, page: Page, query: str, limit: int = 10) -> list[ProductListing]:
        """Extract product listings from a search results page."""

    @abstractmethod
    async def extract_product_data(self, page: Page, url: str) -> ProductListing | None:
        """Extract full product data from a product detail page."""

    async def search(self, query: str, limit: int = 10) -> list[ProductListing]:
        from scrapers.http_search import http_search

        # HTTP search first (faster, bypasses many bot blocks)
        try:
            http_results = await asyncio.to_thread(
                http_search, self.platform_id, query, limit, self.category
            )
            valid = [r for r in http_results if r.name and len(r.name.strip()) >= 10]
            if valid:
                logger.info("%s HTTP search returned %d results", self.platform_id, len(valid))
                return valid
        except Exception as e:
            logger.debug("%s HTTP search error: %s", self.platform_id, e)

        page = await self._new_page()
        try:
            url = self.build_search_url(query)
            if not await self.fetch_with_retry(page, url):
                await self.save_screenshot(page, "search_failed")
                return []
            try:
                await page.wait_for_load_state("networkidle", timeout=30000)
            except Exception:
                await page.wait_for_timeout(3000)
            await self._dismiss_popups(page)
            return await self.extract_search_results(page, query, limit)
        except Exception as e:
            logger.exception("%s search error: %s", self.platform_id, e)
            await self.save_screenshot(page, "search_error")
            return []
        finally:
            await page.context.close()

    async def scrape_product(self, url: str) -> ProductListing | None:
        from scrapers.http_product import fetch_product_page

        try:
            listing = await asyncio.to_thread(
                fetch_product_page, url, self.platform_id, self.category
            )
            if listing and listing.name:
                return listing
        except Exception as e:
            logger.debug("%s HTTP product fetch: %s", self.platform_id, e)

        page = await self._new_page()
        try:
            if not await self.fetch_with_retry(page, url):
                return None
            try:
                await page.wait_for_load_state("networkidle", timeout=30000)
            except Exception:
                await page.wait_for_timeout(3000)
            return await self.extract_product_data(page, url)
        except Exception as e:
            logger.exception("%s product scrape error: %s", self.platform_id, e)
            return None
        finally:
            await page.context.close()


class PlatformScraper(BaseScraper):
    """E-commerce marketplace scraper."""

    category: str = ""

    def __init__(self, category: str = "") -> None:
        super().__init__()
        self.category = category


class BrandScraper(BaseScraper):
    """Brand official website scraper — source of truth."""

    brand_id: str = ""
    brand_name: str = ""

    def __init__(self, brand_id: str, brand_name: str, category: str = "") -> None:
        super().__init__()
        self.brand_id = brand_id
        self.brand_name = brand_name
        self.category = category

    def _official_listing(self, **kwargs: Any) -> ProductListing:
        return ProductListing(
            platform=f"official_{self.brand_id}",
            brand=self.brand_name,
            category=self.category,
            is_official=True,
            **kwargs,
        )
