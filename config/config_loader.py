"""Load and resolve category / platform / brand configuration."""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from config.settings import CONFIG_DIR

CONFIG_FILES = {
    "categories": CONFIG_DIR / "categories.yaml",
    "platforms": CONFIG_DIR / "platforms.yaml",
    "brands": CONFIG_DIR / "brands.yaml",
}


@lru_cache
def _load_yaml(name: str) -> dict[str, Any]:
    path = CONFIG_FILES[name]
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def get_all_categories() -> dict[str, dict]:
    return _load_yaml("categories")["categories"]


def get_category(category_id: str) -> dict | None:
    return get_all_categories().get(category_id)


def get_all_platforms() -> dict[str, dict]:
    return _load_yaml("platforms")["platforms"]


def get_platform(platform_id: str) -> dict | None:
    return get_all_platforms().get(platform_id)


def get_all_brands() -> dict[str, dict]:
    return _load_yaml("brands")["brands"]


def get_brand(brand_id: str) -> dict | None:
    return get_all_brands().get(brand_id)


def get_platforms_for_category(category_id: str) -> list[str]:
    cat = get_category(category_id)
    if not cat:
        return []
    return cat.get("platforms", [])


def get_brands_for_category(category_id: str) -> list[str]:
    """Return brand IDs whose primary or secondary category matches."""
    result = []
    for brand_id, brand in get_all_brands().items():
        primary = brand.get("category")
        also = brand.get("also_categories", [])
        if primary == category_id or category_id in also:
            result.append(brand_id)
    return result


def detect_category(query: str, brand_hint: str | None = None) -> str | None:
    """Infer category from search query keywords and optional brand hint."""
    query_lower = query.lower()

    if brand_hint:
        brand = get_brand(brand_hint.lower().replace(" ", "_").replace("'", ""))
        if brand:
            return brand.get("category")

    best_category: str | None = None
    best_score = 0
    for cat_id, cat in get_all_categories().items():
        score = sum(1 for kw in cat.get("keywords", []) if kw in query_lower)
        if score > best_score:
            best_score = score
            best_category = cat_id
    return best_category


def detect_brand(query: str) -> str | None:
    """Match brand name in query string."""
    query_lower = query.lower()
    for brand_id, brand in get_all_brands().items():
        name = brand["display_name"].lower()
        if name in query_lower or brand_id.replace("_", " ") in query_lower:
            return brand_id
        for alias in brand.get("aliases", []):
            if alias.lower() in query_lower:
                return brand_id
    return None


def infer_brand_from_query(query: str) -> str:
    stopwords = {"the", "a", "an", "for", "with", "and", "or", "new", "original", "buy"}
    for token in query.split():
        clean = token.strip(".,!?()").lower()
        if len(clean) >= 2 and clean not in stopwords:
            return token.strip(".,!?()")
    return query.split()[0] if query.split() else ""


def extract_brand_display_name(brand_id: str | None, query: str) -> str:
    if brand_id:
        brand = get_brand(brand_id)
        if brand:
            return brand["display_name"]
    return infer_brand_from_query(query)


def resolve_search_scope(
    query: str,
    category: str | None = None,
    brand: str | None = None,
    platforms: list[str] | None = None,
) -> dict[str, Any]:
    """
    Determine which platforms and brand official sites to scrape for a search.

    Returns dict with: category, brand, platforms, brands_to_index
    """
    resolved_brand = brand or detect_brand(query)
    resolved_category = category or (
        get_brand(resolved_brand)["category"] if resolved_brand and get_brand(resolved_brand) else None
    )
    resolved_category = resolved_category or detect_category(query, resolved_brand)

    if not resolved_category:
        # Universal fallback — works for any product via major marketplaces
        resolved_category = "general"

    if resolved_category == "general":
        cat_platforms = ["amazon", "flipkart", "meesho", "snapdeal"]
        cat_info = {
            "display_name": "General",
            "description": "Universal search across major Indian marketplaces",
            "platforms": cat_platforms,
        }
    else:
        cat_platforms = get_platforms_for_category(resolved_category)
        cat_info = get_category(resolved_category) or {}

    if platforms:
        cat_platforms = [p for p in platforms if p in get_all_platforms()]

    # Meesho is mandatory — most counterfeits surface there
    if "meesho" in get_all_platforms() and "meesho" not in cat_platforms:
        cat_platforms = list(cat_platforms) + ["meesho"]

    if resolved_category == "general":
        cat_brands = [resolved_brand] if resolved_brand else []
    else:
        cat_brands = get_brands_for_category(resolved_category)
        if resolved_brand and resolved_brand not in cat_brands:
            cat_brands = [resolved_brand] + cat_brands

    return {
        "query": query,
        "category": resolved_category,
        "category_info": cat_info,
        "brand": resolved_brand,
        "brand_display": extract_brand_display_name(resolved_brand, query),
        "platforms": cat_platforms,
        "brands": cat_brands[:5],  # cap brand official scrapes per search
    }


def list_categories_summary() -> list[dict]:
    """Summary for API / UI — categories with platform and brand counts."""
    summary = []
    for cat_id, cat in get_all_categories().items():
        summary.append({
            "id": cat_id,
            "display_name": cat["display_name"],
            "description": cat.get("description", ""),
            "subcategories": cat.get("subcategories", []),
            "platform_count": len(cat.get("platforms", [])),
            "brand_count": len(get_brands_for_category(cat_id)),
            "platforms": cat.get("platforms", []),
            "brands": get_brands_for_category(cat_id),
        })
    return summary
