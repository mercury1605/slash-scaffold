"""Application settings, read from environment variables (and an optional .env file)."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "{{PROJECT_NAME}}"
    app_version: str = "0.1.0"
    # SQLite file by default so the app runs with zero setup.
    # "sqlite://" (no path) keeps everything in memory.
    # Postgres example: postgresql+psycopg://app:app@localhost:5432/app
    database_url: str = "{{DEFAULT_DATABASE_URL}}"
    debug: bool = False
    # Browser origins allowed to call the API, comma separated; empty disables CORS.
    # The default is the Vite dev server, so a React frontend works without setup.
    cors_origins: str = "http://localhost:5173"


@lru_cache
def get_settings() -> Settings:
    return Settings()
