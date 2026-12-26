import asyncio

import httpx
import pytest

from app.storage import ObjectNotFound, ObjectTooLarge, StorageError, SupabaseStorage


def run(handler, call, key="sb_secret_test"):
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await call(SupabaseStorage(client, "https://p.example/", key, "bucket"))

    return asyncio.run(go())


def test_upload_url():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={"url": "/object/upload/sign/bucket/a.txt?token=t"})

    url = run(handler, lambda s: s.create_upload_url("a.txt"))
    assert url == "https://p.example/storage/v1/object/upload/sign/bucket/a.txt?token=t"
    assert seen[0].headers["apikey"] == "sb_secret_test"
    assert "authorization" not in seen[0].headers


def test_legacy_jwt_key_is_also_a_bearer_token():
    def handler(request):
        assert request.headers["authorization"] == "Bearer eyJ-test"
        return httpx.Response(200, content=b"ok")

    assert run(handler, lambda s: s.download("a.txt", 10), key="eyJ-test") == b"ok"


@pytest.mark.parametrize(
    ("response", "error"),
    [
        (httpx.Response(404), ObjectNotFound),
        (httpx.Response(400, json={"statusCode": "404"}), ObjectNotFound),
        (httpx.Response(500), StorageError),
        (httpx.Response(200, content=b"x" * 11), ObjectTooLarge),
    ],
    ids=["404", "400-meaning-404", "server-error", "too-large"],
)
def test_download_errors(response, error):
    with pytest.raises(error):
        run(lambda request: response, lambda s: s.download("a.txt", 10))


def test_delete_sends_exact_paths_and_skips_an_empty_list():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json=[])

    run(handler, lambda s: s.delete([]))
    run(handler, lambda s: s.delete(["a.txt", "b.pdf"]))
    [request] = seen
    assert (request.method, request.url.path) == ("DELETE", "/storage/v1/object/bucket")
    assert request.content == b'{"prefixes":["a.txt","b.pdf"]}'


def test_delete_failure_raises():
    with pytest.raises(StorageError):
        run(lambda request: httpx.Response(500), lambda s: s.delete(["a.txt"]))
