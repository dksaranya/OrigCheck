"""Analyze product from a pasted URL — compare across platforms."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field

from pipeline.url_orchestrator import UrlAnalysisOrchestrator
from pipeline.url_parser import is_valid_product_url, parse_product_url

router = APIRouter()


class AnalyzeUrlRequest(BaseModel):
    url: str = Field(
        ...,
        min_length=12,
        examples=["https://www.nykaa.com/neutrogena-ultra-sheer-sunscreen-spf-50/p/12345"],
    )
    platforms: list[str] | None = Field(None, description="Limit comparison platforms")
    limit_per_source: int = Field(8, ge=1, le=20)


@router.post("/analyze-url/preview")
def preview_url(request: AnalyzeUrlRequest):
    """Preview what will be scraped from the pasted URL."""
    if not is_valid_product_url(request.url):
        return {"valid": False, "error": "Unrecognized product URL"}
    parsed = parse_product_url(request.url)
    return {"valid": True, "parsed": parsed}


@router.post("/analyze-url")
async def analyze_product_url(request: AnalyzeUrlRequest):
    """
    Scrape the user's product link as reference, search other platforms,
    classify each listing as authentic / on-sale / suspicious / likely fake.
    """
    orchestrator = UrlAnalysisOrchestrator()
    result = await orchestrator.run(
        url=request.url.strip(),
        platforms=request.platforms,
        limit_per_source=request.limit_per_source,
    )
    if result.get("error"):
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail=result["error"])
    return result
