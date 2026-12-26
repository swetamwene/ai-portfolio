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
    # Must match the vector(...) column in the migration.
    embedding_dim: int = 768
    # Our own choice: the docs state no per-request limit for batchEmbedContents.
    embedding_batch_size: int = 50
    web_origin: str = ""

    @property
    def cors_origins(self) -> list[str]:
        origins = ["http://localhost:3000"]
        if self.web_origin:
            origins.append(self.web_origin.rstrip("/"))
        return origins


@lru_cache
def get_settings() -> Settings:
    return Settings()
