"""Registry — maps platform/brand IDs to scraper classes with category-aware resolution."""

from __future__ import annotations

import importlib
import logging
from typing import Type

from config.config_loader import get_all_brands, get_all_platforms, get_brand, get_platform
from scrapers.base_scraper import BaseScraper, BrandScraper, PlatformScraper

logger = logging.getLogger(__name__)

_last_scraper_error: str | None = None


def get_last_scraper_error() -> str | None:
    return _last_scraper_error

PLATFORM_MODULE = "scrapers.platforms"
BRAND_MODULE = "scrapers.brands"


def _import_class(module_path: str, class_name: str) -> Type[BaseScraper]:
    module = importlib.import_module(module_path)
    return getattr(module, class_name)


def get_platform_scraper(platform_id: str, category: str = "") -> PlatformScraper | None:
    global _last_scraper_error
    platform = get_platform(platform_id)
    if not platform:
        _last_scraper_error = f"Unknown platform: {platform_id}"
        logger.warning(_last_scraper_error)
        return None
    class_name = platform["scraper_class"]
    try:
        cls = _import_class(f"{PLATFORM_MODULE}.{platform_id}_scraper", class_name)
        scraper: PlatformScraper = cls(category=category)
        scraper.platform_id = platform_id
        scraper.base_url = platform["base_url"]
        scraper.search_url_template = platform["search_url"]
        _last_scraper_error = None
        return scraper
    except (ImportError, AttributeError) as e:
        _last_scraper_error = str(e)
        logger.error("Failed to load scraper %s: %s", class_name, e)
        return None


def get_brand_scraper(brand_id: str) -> BrandScraper | None:
    brand = get_brand(brand_id)
    if not brand:
        logger.warning("Unknown brand: %s", brand_id)
        return None
    class_name = brand["scraper_class"]
    try:
        if class_name == "GenericBrandScraper":
            cls = _import_class(f"{BRAND_MODULE}.generic_brand_scraper", class_name)
        else:
            cls = _import_class(f"{BRAND_MODULE}.brand_scrapers", class_name)
        scraper: BrandScraper = cls(
            brand_id=brand_id,
            brand_name=brand["display_name"],
            category=brand.get("category", ""),
        )
        scraper.platform_id = f"official_{brand_id}"
        scraper.base_url = brand["official_url"]
        search_path = brand.get("search_path", "/search?q={query}")
        scraper.search_url_template = brand["official_url"].rstrip("/") + search_path
        return scraper
    except (ImportError, AttributeError) as e:
        logger.error("Failed to load brand scraper %s: %s", class_name, e)
        return None


def get_scrapers_for_scope(platforms: list[str], brands: list[str], category: str) -> dict:
    """Return instantiated scrapers for a resolved search scope."""
    platform_scrapers = []
    for pid in platforms:
        s = get_platform_scraper(pid, category)
        if s:
            platform_scrapers.append(s)

    brand_scrapers = []
    for bid in brands:
        s = get_brand_scraper(bid)
        if s:
            brand_scrapers.append(s)

    return {
        "platforms": platform_scrapers,
        "brands": brand_scrapers,
    }


from pipeline.url_parser import parse_product_url


def get_scraper_for_url(url: str, category: str = ""):
    """
    Return scraper instance for a product URL.

    Returns (scraper, parsed_info) or (None, parsed_info).
    """
    parsed = parse_product_url(url)
    platform_id = parsed.get("platform_id")
    brand_id = parsed.get("brand_id")

    if parsed["source_type"] == "brand_official" and brand_id:
        scraper = get_brand_scraper(brand_id)
        if scraper:
            return scraper, parsed

    if platform_id and not str(platform_id).startswith("official_"):
        scraper = get_platform_scraper(platform_id, category)
        if scraper:
            return scraper, parsed

    if brand_id:
        scraper = get_brand_scraper(brand_id)
        if scraper:
            parsed["source_type"] = "brand_official"
            return scraper, parsed

    return None, parsed


def list_available_sources() -> dict:
    return {
        "platforms": [
            {"id": k, **{kk: v for kk, v in val.items() if kk != "scraper_class"}}
            for k, val in get_all_platforms().items()
        ],
        "brands": [
            {"id": k, **{kk: v for kk, v in val.items() if kk != "scraper_class"}}
            for k, val in get_all_brands().items()
        ],
    }
