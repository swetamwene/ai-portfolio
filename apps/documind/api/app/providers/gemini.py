"""Gemini embeddings over REST.

gemini-embedding-2 takes the task as a text prefix (it has no task_type field), and
normalises shortened vectors itself.
"""

import httpx

from app.providers.base import ProviderError, ProviderRateLimited

BASE_URL = "https://generativelanguage.googleapis.com/v1beta"


class GeminiEmbedder:
    def __init__(
        self,
        client: httpx.AsyncClient,
        api_key: str,
        model: str,
        dimensions: int,
        batch_size: int,
    ) -> None:
        self._client = client
        self._api_key = api_key
        self._model = f"models/{model}"
        self._dimensions = dimensions
        self._batch_size = batch_size

    async def embed_documents(self, title: str, texts: list[str]) -> list[list[float]]:
        """One vector per text, in the same order."""
        title = " ".join(title.split()) or "none"
        inputs = [f"title: {title} | text: {text}" for text in texts]
        vectors: list[list[float]] = []
        for start in range(0, len(inputs), self._batch_size):
            vectors += await self._embed_batch(inputs[start : start + self._batch_size])
        return vectors

    async def embed_query(self, question: str) -> list[float]:
        return (await self._embed_batch([f"task: search result | query: {question}"]))[0]

    async def _embed_batch(self, inputs: list[str]) -> list[list[float]]:
        # One request, with its own Content, per input. Several parts or inputs sharing
        # one Content would come back as a single combined embedding.
        body = {
            "requests": [
                {
                    "model": self._model,
                    "content": {"parts": [{"text": text}]},
                    "embedContentConfig": {"outputDimensionality": self._dimensions},
                }
                for text in inputs
            ]
        }
        try:
            response = await self._client.post(
                f"{BASE_URL}/{self._model}:batchEmbedContents",
                headers={"x-goog-api-key": self._api_key},  # header, so it stays out of URLs
                json=body,
            )
        except httpx.HTTPError as exc:
            raise ProviderError(f"embedding request failed: {type(exc).__name__}") from exc

        if response.status_code == 429:
            raise ProviderRateLimited("embedding quota reached")
        if response.status_code != 200:
            raise ProviderError(f"embedding request returned HTTP {response.status_code}")
        try:
            vectors = [item["values"] for item in response.json()["embeddings"]]
        except (ValueError, KeyError, TypeError) as exc:
            raise ProviderError("embedding response had an unexpected shape") from exc

        # Storing a short or misaligned batch would attach vectors to the wrong chunks.
        if len(vectors) != len(inputs):
            raise ProviderError(f"expected {len(inputs)} embeddings, got {len(vectors)}")
        if any(len(vector) != self._dimensions for vector in vectors):
            raise ProviderError(f"expected {self._dimensions} dimensions per embedding")
        return vectors
