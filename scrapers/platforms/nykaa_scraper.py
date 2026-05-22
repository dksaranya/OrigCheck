"""Nykaa scraper — API + HTTP fallback + Playwright."""

from __future__ import annotations

import json
import logging
import re

from playwright.async_api import Page

from scrapers.base_scraper import PlatformScraper
from scrapers.http_fetcher import extract_product_id, fetch_html, get_session, slug_to_product_name
from scrapers.platform_utils import get_page_html, make_listing
from origcheck.types import ProductListing

logger = logging.getLogger(__name__)


class NykaaScraper(PlatformScraper):
    async def scrape_product(self, url: str) -> ProductListing | None:
        # 1) Nykaa mobile API (works when product exists)
        listing = self._from_api(url)
        if listing:
            return listing

        # 2) curl_cffi HTML parse
        listing = self._from_html(url)
        if listing:
            return listing

        # 3) Playwright (may work on some networks)
        try:
            return await super().scrape_product(url)
        except Exception as e:
            logger.warning("Nykaa playwright failed: %s", e)
            return None

    def _from_api(self, url: str) -> ProductListing | None:
        pid = extract_product_id(url)
        if not pid:
            return None
        session = get_session()
        if not session:
            return None
        try:
            r = session.get(
                f"https://www.nykaa.com/app-api/index.php/products/details?product_id={pid}",
                timeout=20,
            )
            if r.status_code != 200:
                return None
            data = r.json()
            if data.get("status") == "fail" or not data.get("response"):
                return None
            return self._parse_api_product(data["response"], url, pid)
        except Exception as e:
            logger.debug("Nykaa API error: %s", e)
            return None

    def _parse_api_product(self, p: dict, url: str, pid: str) -> ProductListing | None:
        name = p.get("name") or p.get("title") or ""
        price = float(p.get("price") or p.get("offer_price") or p.get("final_price") or 0)
        mrp = float(p.get("mrp") or p.get("price") or price)
        images = []
        if p.get("primary_image"):
            images.append(p["primary_image"])
        if p.get("images"):
            images.extend(p["images"][:5])
        specs_text = self._extract_specs_text(p)
        return ProductListing(
            name=name,
            price=price,
            mrp=mrp,
            platform=self.platform_id,
            category="beauty",
            url=url,
            product_id=pid,
            description=p.get("description", "") or "",
            ingredients=p.get("ingredients", "") or "",
            images=images[:5],
            brand=p.get("brand_name", "") or p.get("brand", ""),
            metadata={"source": "nykaa_api", "specs_text": specs_text, "raw_title": name},
        )

    @staticmethod
    def _extract_specs_text(data: dict) -> str:
        parts: list[str] = []
        for key in (
            "quantity", "pack_size", "net_weight", "product_size", "size", "pack",
            "variant_name", "sku_name",
        ):
            val = data.get(key)
            if val:
                parts.append(str(val))
        for opt in data.get("options") or data.get("variants") or []:
            if isinstance(opt, dict):
                for k in ("name", "value", "title", "pack_size", "quantity"):
                    if opt.get(k):
                        parts.append(str(opt[k]))
        return " ".join(parts)

    def _from_html(self, url: str) -> ProductListing | None:
        status, html = fetch_html(url, referer="https://www.nykaa.com/")
        if not html or len(html) < 1000:
            return None

        name, price, mrp, images, description = self._from_json_ld(html)

        if not name:
            m = re.search(r"<title>([^<|]+)", html, re.I)
            if m:
                name = m.group(1).strip()
                name = re.sub(r"\s*Buy\s+.*", "", name, flags=re.I).strip()

        if not name or name.lower() in ("nykaa", "nykaa logo", ""):
            name = slug_to_product_name(url)

        if price is None:
            for pat in [
                r'"offerPrice"\s*:\s*"?(\d{2,5})"?\s*[,}]',
                r'"finalPrice"\s*:\s*"?(\d{2,5})"?\s*[,}]',
                r'"price"\s*:\s*"?(\d{2,5})"?\s*[,}]',
                r'"mrp"\s*:\s*"?(\d{2,5})"?\s*[,}]',
                r'product:price:amount"\s+content="(\d{2,5})"',
            ]:
                m = re.search(pat, html)
                if m:
                    val = float(m.group(1))
                    if val >= 99:
                        price = val
                        break

        if mrp is None and price:
            mrp = price

        pid = extract_product_id(url)
        if not name:
            return None

        specs_text = self._specs_from_html(html)
        return ProductListing(
            name=name,
            price=price or 0.0,
            mrp=mrp,
            platform=self.platform_id,
            category="beauty",
            url=url,
            product_id=pid or "",
            description=description,
            images=images[:5],
            metadata={
                "source": "nykaa_html",
                "http_status": status,
                "specs_text": specs_text,
                "raw_title": name,
            },
        )

    @staticmethod
    def _specs_from_html(html: str) -> str:
        parts: list[str] = []
        for pat in (
            r'"quantity"\s*:\s*"([^"]+)"',
            r'"pack_size"\s*:\s*"([^"]+)"',
            r'"product_size"\s*:\s*"([^"]+)"',
            r'"net_weight"\s*:\s*"([^"]+)"',
            r'Net\s*(?:Wt|Weight|Content)\s*[:\-]?\s*(\d+(?:\.\d+)?\s*(?:g|gm|ml)\b)',
        ):
            for m in re.finditer(pat, html, re.I):
                parts.append(m.group(1))
        return " ".join(parts)

    @staticmethod
    def _from_json_ld(html: str) -> tuple[str, float | None, float | None, list[str], str]:
        name, price, mrp, images, description = "", None, None, [], ""
        for block in re.findall(r'<script type="application/ld\+json">(.+?)</script>', html, re.S):
            try:
                data = json.loads(block)
            except json.JSONDecodeError:
                continue
            items = data if isinstance(data, list) else [data]
            for item in items:
                if not isinstance(item, dict) or item.get("@type") not in ("Product", "product"):
                    continue
                name = item.get("name", name)
                description = item.get("description", description)
                img = item.get("image")
                if isinstance(img, list):
                    images = img
                elif isinstance(img, str):
                    images = [img]
                offers = item.get("offers")
                if isinstance(offers, dict):
                    price = NykaaScraper._to_float(offers.get("price"))
                    mrp = NykaaScraper._to_float(offers.get("highPrice")) or price
        return name, price, mrp, images, description

    @staticmethod
    def _to_float(v) -> float | None:
        if v is None:
            return None
        try:
            return float(str(v).replace(",", ""))
        except ValueError:
            return None

    async def extract_search_results(self, page: Page, query: str, limit: int = 10) -> list[ProductListing]:
        soup = await get_page_html(page)
        results = []
        for card in soup.select(".productWrapper, [data-at='product-card'], .css-xrzmfa")[:limit]:
            title_el = card.select_one(".product-name, .css-xrzmfa, h2, .name")
            price_el = card.select_one(".price, .css-17x46n5, [class*='price']")
            link_el = card.select_one("a[href*='/p/']")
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
        try:
            await page.wait_for_selector("h1, meta[property='og:title']", timeout=15000)
        except Exception:
            await page.wait_for_timeout(3000)
        soup = await get_page_html(page)
        name, price, mrp, images, description = self._from_json_ld(str(soup))
        if not name:
            title = soup.select_one("h1, meta[property='og:title']")
            name = title.get("content") if title and title.name == "meta" else (title.get_text(strip=True) if title else "")
        if not name:
            name = slug_to_product_name(url)
        pid = extract_product_id(url)
        return ProductListing(
            name=name,
            price=price or 0.0,
            mrp=mrp,
            platform=self.platform_id,
            category="beauty",
            url=url,
            product_id=pid or "",
            description=description,
            images=images,
            metadata={"source": "nykaa_playwright"},
        )
