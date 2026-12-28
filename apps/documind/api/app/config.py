"""Settings come from environment variables only, so tests never read a real .env file."""

from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: SecretStr = SecretStr("")
    supabase_url: str = ""
    supabase_service_role_key: SecretStr = SecretStr("")
    gemini_api_key: SecretStr = SecretStr("")
    embedding_model: str = "gemini-embedding-2"
    generation_model: str = "gemini-3.5-flash-lite"
    # Refuse without calling the model if the closest passage is below this cosine
    # similarity. 0 leaves the gate off until it is tuned on the development questions.
    min_similarity: float = 0.0
    upstash_redis_rest_url: str = ""
    upstash_redis_rest_token: SecretStr = SecretStr("")
    vercel: str = ""  # Vercel sets VERCEL=1
    cron_secret: SecretStr = SecretStr("")  # Vercel sends it with cron requests
    # Must match the vector(...) column in the migration.
    embedding_dim: int = 768
    # Our own choice: the docs state no per-request limit for batchEmbedContents.
    embedding_batch_size: int = 50
    web_origin: str = ""  # one or more web URLs, separated by commas

    @property
    def cors_origins(self) -> list[str]:
        deployed = [url.strip().rstrip("/") for url in self.web_origin.split(",")]
        return ["http://localhost:3000", *filter(None, deployed)]


@lru_cache
def get_settings() -> Settings:
    return Settings()
