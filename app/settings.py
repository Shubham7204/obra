"""Application settings, loaded from environment.

Kept dependency-free (pydantic-settings only) so any module can import it
without dragging in FastAPI or the rest of the app.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- App ---
    app_env: str = "development"
    app_host: str = "127.0.0.1"
    app_port: int = 8000
    app_secret: str = "change-me-in-production"

    # --- Database ---
    # SQLite default; swap to postgresql+psycopg://... in production.
    # The engine factory in app/db.py is the only place that interprets this.
    database_url: str = "sqlite:///./data/carousel.db"

    # --- LLM ---
    llm_provider: str = "gemini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.1-flash-lite"
    llm_daily_token_cap: int = 200_000

    # --- Export ---
    export_dir: str = "./data/exports"

    @property
    def is_dev(self) -> bool:
        return self.app_env == "development"

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def export_dir_path(self) -> Path:
        return Path(self.export_dir)


@lru_cache
def get_settings() -> Settings:
    return Settings()
