"""FastAPI application entry point."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from api.routers import analyze, brands, categories, products, search
from config.config_loader import get_all_platforms
from config.settings import get_settings
from database.database import init_db

WEB_DIST = Path(__file__).resolve().parent.parent / "web" / "dist"


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    _check_dependencies()
    yield


def _check_dependencies() -> None:
    missing = []
    for pkg in ("bs4", "playwright", "groq", "curl_cffi"):
        try:
            __import__(pkg)
        except ImportError:
            missing.append("beautifulsoup4" if pkg == "bs4" else pkg)
    if missing:
        import logging
        logging.getLogger("origcheck").warning(
            "Missing packages: %s — run: pip install -r requirements.txt",
            ", ".join(missing),
        )


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        description="Product authenticity risk analysis across Indian e-commerce platforms",
        version="1.0.0",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(analyze.router, prefix="/api", tags=["analyze"])
    app.include_router(search.router, prefix="/api", tags=["search"])
    app.include_router(products.router, prefix="/api", tags=["products"])
    app.include_router(brands.router, prefix="/api", tags=["brands"])
    app.include_router(categories.router, prefix="/api", tags=["categories"])

    @app.get("/health")
    def health():
        return {"status": "ok", "app": settings.app_name}

    @app.get("/api/platforms")
    def list_platforms():
        platforms = get_all_platforms()
        return {
            "platforms": [
                {"id": k, "display_name": v["display_name"], "categories": v.get("categories", [])}
                for k, v in platforms.items()
            ]
        }

    if WEB_DIST.exists():
        app.mount("/assets", StaticFiles(directory=WEB_DIST / "assets"), name="assets")

        @app.get("/{full_path:path}")
        def spa_fallback(full_path: str):
            if full_path.startswith("api"):
                return {"detail": "Not found"}
            index = WEB_DIST / "index.html"
            if index.exists():
                return FileResponse(index)
            return {"detail": "Frontend not built. Run: cd web && npm run build"}

    return app


app = create_app()
