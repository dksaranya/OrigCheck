"""Application settings — loaded from environment with sensible defaults."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = PROJECT_ROOT / "config"
DATA_DIR = PROJECT_ROOT / "data"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # App
    app_name: str = "OrigCheck"
    debug: bool = False

    # Database
    database_url: str = f"sqlite:///{DATA_DIR / 'origcheck.db'}"

    # ChromaDB
    chroma_persist_dir: str = str(DATA_DIR / "chroma")

    # Scraping
    scrape_min_delay: float = 2.0
    scrape_max_delay: float = 5.0
    scrape_max_retries: int = 3
    scrape_headless: bool = True

    # Matching thresholds
    text_similarity_threshold: float = 0.82
    image_similarity_threshold: float = 0.75
    name_edit_distance_typo_max: int = 3

    # Scoring weights (must sum to 1.0)
    weight_price: float = 0.30
    weight_seller: float = 0.25
    weight_name: float = 0.20
    weight_listing: float = 0.15
    weight_review: float = 0.10

    # Price deviation
    price_deviation_threshold_pct: float = 35.0

    # Risk labels
    risk_low_max: int = 25
    risk_medium_max: int = 50
    risk_high_max: int = 75

    # LLM (Groq default — OpenAI-compatible fallback)
    groq_api_key: str = ""
    openai_api_key: str = ""
    llm_provider: str = "groq"
    llm_model: str = "llama-3.3-70b-versatile"
    llm_verdict_cache_hours: int = 24
    llm_min_risk_for_verdict: int = 50  # Medium+ triggers LLM

    # Embedding models
    text_embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    clip_model: str = "openai/clip-vit-base-patch32"

    # Paths
    authentic_data_dir: Path = DATA_DIR / "authentic"
    raw_listings_dir: Path = DATA_DIR / "raw_listings"
    screenshots_dir: Path = DATA_DIR / "screenshots"


@lru_cache
def get_settings() -> Settings:
    return Settings()
