"""Product detail and risk report endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import crud
from database.database import get_db_session
from pipeline.price_history import get_six_month_price_history

router = APIRouter()


@router.get("/product/{listing_id}")
def get_product_report(listing_id: str, db: Session = Depends(get_db_session)):
    report = crud.get_listing_with_report(db, listing_id)
    if not report:
        raise HTTPException(status_code=404, detail="Listing not found")

    listing = report["listing"]
    risk = report["risk"]
    verdict = report["verdict"]
    authentic = report["authentic"]
    price_history_raw = report["price_history"]

    anchor = float(authentic.price or authentic.mrp or 0) if authentic else None
    history, estimated = get_six_month_price_history(db, listing, anchor_price=anchor)

    return {
        "listing": {
            "id": listing.id,
            "name": listing.name,
            "price": listing.price,
            "mrp": listing.mrp,
            "platform": listing.platform,
            "url": listing.url,
            "seller_name": listing.seller_name,
            "seller_rating": listing.seller_rating,
            "review_count": listing.review_count,
            "description": listing.description,
            "ingredients": listing.ingredients,
            "images": listing.images,
            "brand": listing.brand,
            "category": listing.category,
            "is_official": listing.is_official,
        },
        "risk": {
            "overall_score": risk.overall_score,
            "risk_label": risk.risk_label,
            "price_score": risk.price_score,
            "seller_score": risk.seller_score,
            "name_score": risk.name_score,
            "listing_score": risk.listing_score,
            "review_score": risk.review_score,
            "triggered_flags": risk.triggered_flags,
            "signal_details": risk.signal_details,
        } if risk else None,
        "verdict": {
            "verdict_text": verdict.verdict_text,
            "verdict_label": verdict.verdict_label,
            "confidence": verdict.confidence,
            "evidence_points": verdict.evidence_points,
            "recommended_action": verdict.recommended_action,
        } if verdict else None,
        "authentic_reference": {
            "name": authentic.name,
            "price": authentic.price,
            "mrp": authentic.mrp,
            "official_url": authentic.official_url,
            "ingredients": authentic.ingredients,
        } if authentic else None,
        "price_history": history,
        "price_history_estimated": estimated,
        "price_history_months": 6,
    }
