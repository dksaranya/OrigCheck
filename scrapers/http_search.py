"""HTTP-based marketplace search using curl_cffi — works when Playwright is blocked."""

from __future__ import annotations

import logging
import re
from urllib.parse import quote_plus, urljoin

from bs4 import BeautifulSoup

from scrapers.base_scraper import BaseScraper
from origcheck.types import ProductListing

logger = logging.getLogger(__name__)


def _session():
    from curl_cffi import requests
    return requests.Session(impersonate="chrome120")


def _parse_price(text: str) -> float | None:
    if not text:
        return None
    cleaned = re.sub(r"[^\d.]", "", text.replace(",", ""))
    try:
        return float(cleaned)
    except ValueError:
        return None


from pipeline.product_variant import build_product_search_query


def optimize_search_query(product_name: str, brand: str = "") -> str:
    """Short, high-signal query for marketplace search."""
    smart = build_product_search_query(product_name, brand)
    if smart and len(smart) >= 8:
        return smart

    name = product_name
    # strip marketing noise
    for noise in (
        r"-\s*In-Vivo tested.*",
        r"\|\s*Broa.*",
        r"\(.*?\)",
    ):
        name = re.sub(noise, "", name, flags=re.I)
    name = re.sub(r"\s+", " ", name).strip()

    brand_hint = brand or ""
    if not brand_hint:
        m = re.match(r"^(The Derma Co|Neutrogena|Lakmé|Lakme|Mamaearth|boAt|Noise|Nike|Puma|Adidas)", name, re.I)
        if m:
            brand_hint = m.group(1)

    if brand_hint and brand_hint.lower() not in name.lower()[: len(brand_hint) + 5]:
        name = f"{brand_hint} {name}"

    words = name.split()
    # Prefer: brand (up to 3 words) + sunscreen/product type + spf number
    keep = []
    for i, w in enumerate(words):
        keep.append(w)
        if len(keep) >= 10:
            break
    short = " ".join(keep[:8])

    # Minimal fallback for beauty sunscreens
    if "sunscreen" in name.lower() and "spf" in name.lower():
        spf_m = re.search(r"spf\s*(\d+)", name, re.I)
        spf = f"SPF {spf_m.group(1)}" if spf_m else "SPF 50"
        brand_part = brand_hint or " ".join(words[:3])
        minimal = f"{brand_part} sunscreen {spf}"
        return minimal if len(minimal) < len(short) else short

    return short if len(short) >= 5 else name[:80]


def search_flipkart(query: str, limit: int = 8, category: str = "") -> list[ProductListing]:
    session = _session()
    url = f"https://www.flipkart.com/search?q={quote_plus(query)}"
    try:
        r = session.get(url, timeout=30, headers={"Accept-Language": "en-IN,en;q=0.9"})
        if r.status_code != 200 or len(r.text) < 5000:
            return []
    except Exception as e:
        logger.warning("Flipkart HTTP search failed: %s", e)
        return []

    html = r.text
    soup = BeautifulSoup(html, "html.parser")
    results: list[ProductListing] = []
    seen: set[str] = set()

    def add_listing(title: str, href: str, price: float | None, pid: str = "") -> None:
        if not title or len(title) < 12 or href in seen:
            return
        seen.add(href)
        if href.startswith("/"):
            href = urljoin("https://www.flipkart.com", href.split("?")[0])
        if not pid:
            pid_m = re.search(r"pid=([^&]+)", href)
            pid = pid_m.group(1) if pid_m else ""
        results.append(ProductListing(
            name=title.strip(),
            price=price if price else 0.0,
            platform="flipkart",
            category=category,
            url=href,
            product_id=pid,
            metadata={"source": "http_search", "search_snapshot": True},
        ))

    # Primary: product cards with data-id (SSR includes title + price)
    for card in soup.select("div[data-id]"):
        pid = card.get("data-id", "")
        if not pid or len(pid) < 8:
            continue
        link = card.select_one('a[title][href*="/p/"]') or card.select_one('a[href*="/p/"]')
        if not link:
            continue
        title = (link.get("title") or link.get_text(strip=True) or "").strip()
        href = link.get("href", "")
        price = None
        for sel in (".hZ3P6w", ".Nx9bqj", "._30jeq3", "[class*='hZ3P']"):
            pe = card.select_one(sel)
            if pe:
                price = _parse_price(pe.get_text())
                if price:
                    break
        if price is None:
            chunk = str(card)[:4000]
            m = re.search(r"class=\"hZ3P6w\"[^>]*>[^0-9]*([\d,]+)", chunk)
            if m:
                price = _parse_price(m.group(1))
        add_listing(title, href, price, pid)
        if len(results) >= limit:
            return results

    # Fallback: JSON title/url blocks embedded in page
    for title, path in re.findall(r'\{"title"\s*:\s*"([^"]+)"\s*,\s*"url"\s*:\s*"([^"]+)"', html):
        if "/p/" not in path:
            continue
        pid_m = re.search(r"pid=([^&]+)", path)
        pid = pid_m.group(1) if pid_m else ""
        price = None
        if pid:
            idx = html.find(pid)
            if idx > 0:
                chunk = html[max(0, idx - 400) : idx + 1200]
                pm = re.search(r'class="hZ3P6w"[^>]*>[^0-9]*([\d,]+)', chunk)
                if pm:
                    price = _parse_price(pm.group(1))
        add_listing(title, path, price, pid)
        if len(results) >= limit:
            break

    return results[:limit]


def search_amazon(query: str, limit: int = 8, category: str = "") -> list[ProductListing]:
    from curl_cffi import requests

    profiles = ["chrome120", "chrome110", "safari15_5"]
    paths = [
        f"https://www.amazon.in/s?k={quote_plus(query)}",
        f"https://www.amazon.in/s?k={quote_plus(query)}&i=beauty",
    ]
    html = ""
    for profile in profiles:
        session = requests.Session(impersonate=profile)
        try:
            session.get("https://www.amazon.in/", timeout=20)
            for path in paths:
                r = session.get(
                    path,
                    timeout=30,
                    headers={"Accept-Language": "en-IN,en;q=0.9"},
                )
                if r.status_code == 200 and len(r.text) > 10000 and "data-asin" in r.text:
                    html = r.text
                    break
            if html:
                break
        except Exception as e:
            logger.debug("Amazon HTTP search attempt (%s): %s", profile, e)
            continue

    if not html:
        return []

    soup = BeautifulSoup(html, "html.parser")
    results: list[ProductListing] = []
    for card in soup.select('[data-component-type="s-search-result"], .s-result-item[data-asin], div[data-asin]'):
        asin = card.get("data-asin", "")
        if not asin or len(asin) < 5:
            continue
        title_el = card.select_one("h2 a span, h2 span, .a-text-normal, h2 a")
        if not title_el:
            continue
        title = title_el.get_text(strip=True)
        if len(title) < 10:
            continue
        price_el = card.select_one(".a-price .a-offscreen, .a-price-whole")
        link_el = card.select_one("h2 a, a.a-link-normal")
        href = f"https://www.amazon.in/dp/{asin}"
        if link_el and link_el.get("href"):
            href = link_el["href"]
            if href.startswith("/"):
                href = "https://www.amazon.in" + href
        price = _parse_price(price_el.get_text() if price_el else "") or 0.0
        results.append(ProductListing(
            name=title,
            price=price,
            platform="amazon",
            category=category,
            url=href,
            product_id=asin,
            metadata={"source": "http_search", "search_snapshot": True},
        ))
        if len(results) >= limit:
            break
    return results


def search_meesho(query: str, limit: int = 8, category: str = "") -> list[ProductListing]:
    session = _session()
    url = f"https://www.meesho.com/search?q={quote_plus(query)}"
    try:
        r = session.get(url, timeout=30, headers={"Accept-Language": "en-IN,en;q=0.9"})
        if r.status_code != 200:
            return []
        html = r.text
    except Exception as e:
        logger.warning("Meesho HTTP search failed: %s", e)
        return []

    results: list[ProductListing] = []
    seen: set[str] = set()

    # Embedded JSON catalog links
    for title, path in re.findall(
        r'"name"\s*:\s*"([^"]{10,200})"[^}]{0,400}?"slug"\s*:\s*"([^"]+)"',
        html,
    ):
        href = f"https://www.meesho.com/{path}" if not path.startswith("http") else path
        if href in seen:
            continue
        seen.add(href)
        results.append(ProductListing(
            name=title,
            price=0.0,
            platform="meesho",
            category=category,
            url=href,
            metadata={"source": "http_search", "search_snapshot": True},
        ))
        if len(results) >= limit:
            return results

    soup = BeautifulSoup(html, "html.parser")
    for a in soup.select("a[href*='/p/'], a[href*='.meesho.com/']"):
        href = a.get("href", "")
        if not href or href in seen:
            continue
        title = a.get("aria-label") or a.get_text(strip=True)
        if len(title) < 10:
            continue
        seen.add(href)
        if href.startswith("/"):
            href = urljoin("https://www.meesho.com", href)
        results.append(ProductListing(
            name=title[:200],
            price=0.0,
            platform="meesho",
            category=category,
            url=href,
            metadata={"source": "http_search", "search_snapshot": True},
        ))
        if len(results) >= limit:
            break
    return results


def search_tatacliq(query: str, limit: int = 8, category: str = "") -> list[ProductListing]:
    session = _session()
    url = f"https://www.tatacliq.com/search/?searchText={quote_plus(query)}"
    try:
        r = session.get(url, timeout=30)
        if r.status_code != 200:
            return []
    except Exception as e:
        logger.warning("TataCliq HTTP search failed: %s", e)
        return []

    soup = BeautifulSoup(r.text, "html.parser")
    results: list[ProductListing] = []
    for card in soup.select("a[href*='/p-'], .ProductModule, [class*='ProductCard']")[: limit * 3]:
        if card.name != "a":
            link = card.select_one("a[href]")
            if not link:
                continue
            a = link
        else:
            a = card
        href = a.get("href", "")
        title = a.get("title") or a.get_text(strip=True)
        if len(title) < 10:
            continue
        if href.startswith("/"):
            href = urljoin("https://www.tatacliq.com", href)
        parent = a.find_parent("div") or a
        price_el = parent.select_one("[class*='price'], [class*='Price']")
        price = _parse_price(price_el.get_text() if price_el else "") or 0.0
        results.append(ProductListing(
            name=title[:200],
            price=price,
            platform="tatacliq",
            category=category,
            url=href,
            metadata={"source": "http_search", "search_snapshot": True},
        ))
        if len(results) >= limit:
            break
    return results


def search_jiomart(query: str, limit: int = 8, category: str = "") -> list[ProductListing]:
    session = _session()
    url = f"https://www.jiomart.com/search/{quote_plus(query)}"
    try:
        r = session.get(url, timeout=30, headers={"Accept-Language": "en-IN,en;q=0.9"})
        if r.status_code != 200:
            return []
        html = r.text
    except Exception as e:
        logger.warning("JioMart HTTP search failed: %s", e)
        return []

    results: list[ProductListing] = []
    seen: set[str] = set()
    soup = BeautifulSoup(html, "html.parser")

    for a in soup.select("a[href*='/p/'], a[href*='product']"):
        href = a.get("href", "")
        if not href or href in seen:
            continue
        title = a.get("title") or a.get_text(strip=True)
        if len(title) < 10:
            continue
        seen.add(href)
        if href.startswith("/"):
            href = urljoin("https://www.jiomart.com", href)
        parent = a.find_parent("div") or a
        price_el = parent.select_one("[class*='price'], [class*='Price']")
        price = _parse_price(price_el.get_text() if price_el else "") or 0.0
        results.append(ProductListing(
            name=title[:200],
            price=price,
            platform="jiomart",
            category=category,
            url=href,
            metadata={"source": "http_search", "search_snapshot": True},
        ))
        if len(results) >= limit:
            break

    if not results:
        for title, path in re.findall(r'"product_name"\s*:\s*"([^"]+)"[^}]{0,300}?"url"\s*:\s*"([^"]+)"', html):
            href = path if path.startswith("http") else urljoin("https://www.jiomart.com", path)
            if href in seen:
                continue
            seen.add(href)
            results.append(ProductListing(
                name=title,
                price=0.0,
                platform="jiomart",
                category=category,
                url=href,
                metadata={"source": "http_search", "search_snapshot": True},
            ))
            if len(results) >= limit:
                break
    return results


HTTP_SEARCHERS = {
    "flipkart": search_flipkart,
    "amazon": search_amazon,
    "meesho": search_meesho,
    "tatacliq": search_tatacliq,
    "jiomart": search_jiomart,
}


def http_search(platform_id: str, query: str, limit: int = 8, category: str = "") -> list[ProductListing]:
    fn = HTTP_SEARCHERS.get(platform_id)
    if not fn:
        return []
    try:
        return fn(query, limit, category)
    except Exception as e:
        logger.warning("HTTP search %s failed: %s", platform_id, e)
        return []
