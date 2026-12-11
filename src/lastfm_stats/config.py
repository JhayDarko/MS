from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = Field(
        default="postgresql+psycopg://lastfm:lastfm@localhost:5432/lastfm_stats",
        description="Runtime PostgreSQL pooler URL",
    )
    database_url_direct: str | None = Field(
        default=None,
        description="Direct PostgreSQL URL for Alembic migrations",
    )
    user_timezone: str = "Europe/Madrid"
    lastfm_api_key: str = ""
    lastfm_api_secret: str = ""
    lastfm_username: str = ""
    lastfm_api_url: str = "https://ws.audioscrobbler.com/2.0/"
    lastfm_timeout_seconds: float = 15.0
    lastfm_page_size: int = 200
    lastfm_retry_attempts: int = 3
    lastfm_retry_base_seconds: float = 1.0
    lastfm_sync_overlap_seconds: int = 300
    musicbrainz_contact: str = ""

    @property
    def migration_database_url(self) -> str:
        return self.database_url_direct or self.database_url


@lru_cache
def get_settings() -> Settings:
    return Settings()
