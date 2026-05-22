"""APScheduler — daily re-scraping for tracked products."""

from __future__ import annotations

import asyncio
import logging

from apscheduler.schedulers.background import BackgroundScheduler

from pipeline.orchestrator import PipelineOrchestrator

logger = logging.getLogger(__name__)

_scheduler: BackgroundScheduler | None = None
_tracked_queries: list[dict] = []


def track_query(query: str, category: str | None = None, brand: str | None = None) -> None:
    entry = {"query": query, "category": category, "brand": brand}
    if entry not in _tracked_queries:
        _tracked_queries.append(entry)


async def _refresh_all() -> None:
    orchestrator = PipelineOrchestrator()
    for entry in _tracked_queries:
        try:
            await orchestrator.run_search(
                entry["query"],
                category=entry.get("category"),
                brand=entry.get("brand"),
                use_cache=False,
            )
            logger.info("Refreshed: %s", entry["query"])
        except Exception as e:
            logger.error("Refresh failed for %s: %s", entry["query"], e)


def _run_refresh() -> None:
    asyncio.run(_refresh_all())


def start_scheduler(interval_hours: int = 24) -> BackgroundScheduler:
    global _scheduler
    if _scheduler:
        return _scheduler
    _scheduler = BackgroundScheduler()
    _scheduler.add_job(_run_refresh, "interval", hours=interval_hours, id="daily_refresh")
    _scheduler.start()
    logger.info("Scheduler started — refresh every %d hours", interval_hours)
    return _scheduler


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler:
        _scheduler.shutdown()
        _scheduler = None
