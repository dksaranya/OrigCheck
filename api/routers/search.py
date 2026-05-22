"""Search endpoint — triggers full pipeline with category-aware scraping."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks
from pydantic import BaseModel, Field

from config.config_loader import resolve_search_scope
from pipeline.orchestrator import PipelineOrchestrator
from pipeline.scheduler import track_query

router = APIRouter()


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=2, examples=["Neutrogena Ultra Sheer SPF 50"])
    category: str | None = Field(None, examples=["beauty"])
    brand: str | None = Field(None, examples=["neutrogena"])
    platforms: list[str] | None = None
    limit_per_source: int = Field(8, ge=1, le=20)
    track: bool = Field(False, description="Add to daily refresh schedule")


class SearchScopeResponse(BaseModel):
    query: str
    category: str
    brand: str | None
    platforms: list[str]
    brands: list[str]


@router.post("/search/scope")
def preview_scope(request: SearchRequest) -> SearchScopeResponse:
    """Preview which platforms and brands will be scraped without running scrapers."""
    scope = resolve_search_scope(request.query, request.category, request.brand, request.platforms)
    return SearchScopeResponse(
        query=scope["query"],
        category=scope["category"],
        brand=scope.get("brand"),
        platforms=scope["platforms"],
        brands=scope["brands"],
    )


@router.post("/search")
async def search_products(request: SearchRequest, background_tasks: BackgroundTasks):
    """Run full OrigCheck pipeline: scrape → match → score → verdict."""
    if request.track:
        track_query(request.query, request.category, request.brand)

    orchestrator = PipelineOrchestrator()
    result = await orchestrator.run_search(
        query=request.query,
        category=request.category,
        brand=request.brand,
        platforms=request.platforms,
        limit_per_source=request.limit_per_source,
    )
    return result
