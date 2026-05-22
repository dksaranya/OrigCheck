"""Brand dashboard — flagged listings per brand."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from config.config_loader import get_all_brands, get_brand
from database import crud
from database.database import get_db_session

router = APIRouter()


@router.get("/brands")
def list_brands():
    brands = []
    for brand_id, brand in get_all_brands().items():
        brands.append({
            "id": brand_id,
            "display_name": brand["display_name"],
            "category": brand["category"],
            "subcategory": brand.get("subcategory"),
            "also_categories": brand.get("also_categories", []),
            "official_url": brand["official_url"],
        })
    return {"brands": brands}


@router.get("/brand/{brand_id}")
def get_brand_flagged(
    brand_id: str,
    min_risk: float = Query(50, ge=0, le=100),
    db: Session = Depends(get_db_session),
):
    brand = get_brand(brand_id)
    if not brand:
        return {"error": "Brand not found", "brand_id": brand_id}

    listings = crud.get_flagged_listings_for_brand(db, brand_id, min_risk)
    return {
        "brand": {
            "id": brand_id,
            "display_name": brand["display_name"],
            "category": brand["category"],
            "official_url": brand["official_url"],
        },
        "flagged_count": len(listings),
        "listings": [
            {
                "id": l.id,
                "name": l.name,
                "price": l.price,
                "platform": l.platform,
                "url": l.url,
                "risk_score": l.risk_score.overall_score if l.risk_score else None,
                "risk_label": l.risk_score.risk_label if l.risk_score else None,
            }
            for l in listings
        ],
    }
