"""HTTP fetch with browser impersonation — bypasses many Playwright blocks."""

from __future__ import annotations

import logging
import re
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

_session = None


def get_session():
    global _session
    if _session is None:
        try:
            from curl_cffi import requests
            _session = requests.Session(impersonate="chrome120")
            _session.get("https://www.nykaa.com/", timeout=20)
        except Exception as e:
            logger.warning("curl_cffi session init failed: %s", e)
            return None
    return _session


def fetch_html(url: str, referer: str | None = None) -> tuple[int, str]:
    session = get_session()
    if not session:
        return 0, ""
    headers = {}
    if referer:
        headers["Referer"] = referer
    try:
        from curl_cffi import requests
        r = session.get(url, headers=headers, timeout=30)
        return r.status_code, r.text
    except Exception as e:
        logger.warning("fetch_html failed %s: %s", url, e)
        return 0, ""


def slug_to_product_name(url: str) -> str:
    """Derive human-readable product name from URL path slug."""
    path = urlparse(url).path.strip("/")
    parts = path.split("/")
    slug = parts[0] if parts else path
    if slug == "p" and len(parts) > 1:
        slug = parts[0]
    # nykaa: brand-product-name/p/id → use everything before /p/
    if "/p/" in path:
        slug = path.split("/p/")[0].split("/")[-1]
    name = slug.replace("-", " ")
    name = re.sub(r"\b(\d+)percent\b", r"\1%", name, flags=re.I)
    name = re.sub(r"\bspf\s*(\d+)\b", r"SPF \1", name, flags=re.I)
    return " ".join(w.capitalize() if w.lower() != "spf" else "SPF" for w in name.split())


def extract_product_id(url: str) -> str | None:
    m = re.search(r"/p/(\d+)", url)
    return m.group(1) if m else None
