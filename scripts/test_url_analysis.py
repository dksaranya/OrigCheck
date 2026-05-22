"""Quick end-to-end URL analysis test."""
import asyncio
import json

from pipeline.url_orchestrator import UrlAnalysisOrchestrator

URL = "https://www.nykaa.com/the-derma-co-1percent-hyaluronic-sunscreen-aqua-gel-spf-50/p/19428950"


async def main():
    orch = UrlAnalysisOrchestrator()
    result = await orch.run(URL, limit_per_source=6)
    if result.get("error"):
        print("ERROR:", result["error"])
        return
    stats = result.get("scrape_stats", {})
    print("scrape_stats:", json.dumps(stats, indent=2))
    print("search_query:", result.get("search_query"))
    listings = result.get("results", [])
    print("total results:", len(listings))
    for row in listings[:12]:
        listing = row.get("listing", {})
        auth = row.get("authenticity", {})
        print(
            f"  [{listing.get('platform')}] {auth.get('authenticity_label')} "
            f"Rs{listing.get('price')} — {(listing.get('name') or '')[:55]}"
        )
    print("summary:", result.get("summary"))


if __name__ == "__main__":
    asyncio.run(main())
