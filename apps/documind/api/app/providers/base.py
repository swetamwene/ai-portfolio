"""The interface the rest of the app depends on, so the model vendor can be swapped."""

from typing import Protocol


class ProviderError(Exception):
    """The model service failed or returned something unusable."""


class ProviderRateLimited(ProviderError):
    """Quota reached. Ingestion keeps its cursor and can retry later."""


class Embedder(Protocol):
    async def embed_documents(self, title: str, texts: list[str]) -> list[list[float]]: ...

    async def embed_query(self, question: str) -> list[float]: ...
