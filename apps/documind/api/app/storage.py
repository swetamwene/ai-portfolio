"""Supabase Storage over REST. The secret key stays on the server."""

from typing import Protocol

import httpx


class StorageError(Exception):
    pass


class ObjectNotFound(StorageError):
    pass


class ObjectTooLarge(StorageError):
    pass


class Storage(Protocol):
    async def create_upload_url(self, path: str) -> str: ...

    async def download(self, path: str, max_bytes: int) -> bytes: ...

    async def delete(self, paths: list[str]) -> None: ...


class SupabaseStorage:
    def __init__(self, client: httpx.AsyncClient, url: str, key: str, bucket: str) -> None:
        self._client = client
        self._base = url.rstrip("/") + "/storage/v1"
        self._bucket = bucket
        self._headers = {"apikey": key}
        # Old-style service_role keys are JWTs and also go in Authorization.
        if key.startswith("eyJ"):
            self._headers["Authorization"] = f"Bearer {key}"

    async def create_upload_url(self, path: str) -> str:
        """A URL the browser can PUT this one file to, without any key."""
        try:
            response = await self._client.post(
                f"{self._base}/object/upload/sign/{self._bucket}/{path}", headers=self._headers
            )
            response.raise_for_status()
            return self._base + response.json()["url"]
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            raise StorageError("could not create an upload URL") from exc

    async def download(self, path: str, max_bytes: int) -> bytes:
        url = f"{self._base}/object/{self._bucket}/{path}"
        data = bytearray()
        try:
            async with self._client.stream("GET", url, headers=self._headers) as response:
                if response.status_code != 200:
                    await response.aread()
                    if _is_missing(response):
                        raise ObjectNotFound(path)
                    raise StorageError(f"download returned HTTP {response.status_code}")
                async for part in response.aiter_bytes():
                    data += part
                    if len(data) > max_bytes:
                        raise ObjectTooLarge(path)
        except httpx.HTTPError as exc:
            raise StorageError(f"download failed: {type(exc).__name__}") from exc
        return bytes(data)

    async def delete(self, paths: list[str]) -> None:
        """Paths that no longer exist are not an error, so a retry is safe."""
        if not paths:
            return
        try:
            response = await self._client.request(
                "DELETE",
                f"{self._base}/object/{self._bucket}",
                headers=self._headers,
                json={"prefixes": paths},  # exact object names
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise StorageError("could not delete files") from exc


def _is_missing(response: httpx.Response) -> bool:
    # Storage can report a missing object as HTTP 400 with statusCode "404" in the body.
    if response.status_code == 404:
        return True
    try:
        return response.status_code == 400 and str(response.json().get("statusCode")) == "404"
    except (ValueError, AttributeError):
        return False
