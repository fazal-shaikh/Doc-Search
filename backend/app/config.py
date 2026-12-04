"""Application configuration loaded from environment variables with sensible defaults."""

from functools import lru_cache
from pathlib import Path
from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BACKEND_DIR / "data"
DEFAULT_DB_PATH = DATA_DIR / "documents.db"


class Settings(BaseSettings):
    """Central configuration for database, BM25F ranking, semantic model, and hybrid fusion."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "DocSearch API"
    app_version: str = "1.0.0"

    # Database
    database_url: str = Field(
        default=f"sqlite:///{DEFAULT_DB_PATH.as_posix()}",
        validation_alias=AliasChoices("DATABASE_URL", "DOCSEARCH_DATABASE_URL"),
    )

    # CORS
    cors_origins: list[str] = Field(
        default=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ],
        validation_alias=AliasChoices("CORS_ORIGINS", "DOCSEARCH_CORS_ORIGINS"),
    )

    # Semantic Search
    enable_semantic: bool = Field(
        default=True,
        validation_alias=AliasChoices("ENABLE_SEMANTIC", "DOCSEARCH_ENABLE_SEMANTIC"),
    )
    semantic_model_name: str = Field(
        default="all-MiniLM-L6-v2",
        validation_alias=AliasChoices("SEMANTIC_MODEL_NAME", "DOCSEARCH_SEMANTIC_MODEL_NAME"),
    )

    # BM25F Parameters
    bm25_k1: float = Field(default=1.5, ge=0.1, le=5.0)
    bm25_b: float = Field(default=0.75, ge=0.0, le=1.0)
    bm25_weight_name: float = Field(default=3.0, ge=0.0)
    bm25_weight_category: float = Field(default=2.0, ge=0.0)
    bm25_weight_description: float = Field(default=1.5, ge=0.0)
    bm25_weight_content: float = Field(default=1.0, ge=0.0)

    # Keyword Ranking Bonuses & Thresholds
    bonus_exact_name: float = Field(default=3.0, ge=0.0)
    bonus_exact_phrase: float = Field(default=1.5, ge=0.0)
    bonus_full_coverage: float = Field(default=1.2, ge=0.0)
    keyword_calibration_scale: float = Field(default=10.0, gt=0.0)
    keyword_min_threshold: float = Field(default=18.0, ge=0.0, le=100.0)

    # Hybrid Search & Confidence Thresholds
    hybrid_keyword_weight: float = Field(default=0.6, ge=0.0, le=1.0)
    hybrid_semantic_weight: float = Field(default=0.4, ge=0.0, le=1.0)
    hybrid_category_boost: float = Field(default=8.0, ge=0.0, le=30.0)
    hybrid_min_threshold: float = Field(default=26.0, ge=0.0, le=100.0)
    hybrid_keyword_only_min_threshold: float = Field(default=20.0, ge=0.0, le=100.0)
    confidence_high_threshold: float = Field(default=68.0, ge=0.0, le=100.0)
    confidence_medium_threshold: float = Field(default=42.0, ge=0.0, le=100.0)

    # Seed
    seed_on_startup: bool = Field(
        default=True,
        validation_alias=AliasChoices("SEED_ON_STARTUP", "DOCSEARCH_SEED_ON_STARTUP"),
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance (call get_settings.cache_clear() in tests if env changes)."""
    return Settings()
