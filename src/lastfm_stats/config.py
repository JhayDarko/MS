from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = Field(
        default="postgresql+psycopg://lastfm:lastfm@localhost:5432/lastfm_stats",
        description="SQLAlchemy PostgreSQL connection URL",
    )
    user_timezone: str = "Europe/Madrid"
    lastfm_api_key: str = ""
    lastfm_api_secret: str = ""
    lastfm_username: str = ""
    musicbrainz_contact: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
