"""Settings come from environment variables only, so tests never read a real .env file."""

from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: SecretStr = SecretStr("")
    gemini_api_key: SecretStr = SecretStr("")
    generation_model: str = "gemini-3.5-flash-lite"
    upstash_redis_rest_url: str = ""
    upstash_redis_rest_token: SecretStr = SecretStr("")
    vercel: str = ""  # Vercel sets VERCEL=1
    cron_secret: SecretStr = SecretStr("")  # Vercel sends it with cron requests
    web_origin: str = ""  # one or more web URLs, separated by commas

    @property
    def cors_origins(self) -> list[str]:
        deployed = [url.strip().rstrip("/") for url in self.web_origin.split(",")]
        return ["http://localhost:3000", *filter(None, deployed)]


@lru_cache
def get_settings() -> Settings:
    return Settings()
