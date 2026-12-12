"""Ilova sozlamalari: muhit o'zgaruvchilari va loyiha ildizidagi `.env`."""

from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore", env_ignore_empty=True)

    environment: str = "local"
    database_url: str
    redis_url: str = "redis://localhost:6379/0"
    jwt_secret: str = Field(min_length=32)
    bot_token: str = ""
    webapp_url: str = ""
    admin_panel_url: str = ""
    admin_chat_id: int | None = None
    media_root: str = "media"
    media_base_url: str = "/media"

    init_data_max_age: int = 24 * 3600
    user_token_ttl: int = 24 * 3600
    staff_token_ttl: int = 12 * 3600

    @property
    def cors_origins(self) -> list[str]:
        """Mini App va admin panel manzillarining origin qismi (sxema + host)."""
        parts = (urlsplit(url) for url in (self.webapp_url, self.admin_panel_url) if url)
        return [f"{p.scheme}://{p.netloc}" for p in parts]


@lru_cache
def get_settings() -> Settings:
    return Settings()
