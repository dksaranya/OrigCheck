"""Category listing — drives UI category picker and scrape scope."""

from __future__ import annotations

from fastapi import APIRouter

from config.config_loader import get_brands_for_category, get_category, list_categories_summary

router = APIRouter()


@router.get("/categories")
def list_categories():
    return {"categories": list_categories_summary()}


@router.get("/categories/{category_id}")
def get_category_detail(category_id: str):
    cat = get_category(category_id)
    if not cat:
        return {"error": "Category not found"}
    return {
        "id": category_id,
        "display_name": cat["display_name"],
        "description": cat.get("description"),
        "subcategories": cat.get("subcategories", []),
        "platforms": cat.get("platforms", []),
        "brands": get_brands_for_category(category_id),
        "keywords": cat.get("keywords", []),
    }
