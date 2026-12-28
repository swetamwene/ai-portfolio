"""The Gemini API is faked with httpx.MockTransport: no key and no network."""

import asyncio
import json

import httpx
import pytest

from app.chunking import chunk_pages
from app.providers.base import ProviderError, ProviderRateLimited
from app.providers.gemini import GeminiEmbedder

DIM = 4


def fake_gemini(sent: list[dict]):
    """Like the real service: one embedding for each request (Content) in the batch."""

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        sent.append(body)
        return httpx.Response(
            200, json={"embeddings": [{"values": [0.5] * DIM} for _ in body["requests"]]}
        )

    return handler


def run(handler, call, batch_size=3):
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await call(GeminiEmbedder(client, "test-key", "test-model", DIM, batch_size))

    return asyncio.run(go())


def test_number_of_embeddings_equals_number_of_chunks():
    chunks = chunk_pages(["some words here " * 100], size=200, overlap=20)
    sent: list[dict] = []
    vectors = run(fake_gemini(sent), lambda e: e.embed_documents("Guide", [c.text for c in chunks]))
    assert len(chunks) > 3  # forces more than one batch
    assert len(vectors) == len(chunks)
    assert sum(len(body["requests"]) for body in sent) == len(chunks)


def test_each_chunk_gets_its_own_content_object():
    sent: list[dict] = []
    run(fake_gemini(sent), lambda e: e.embed_documents("My  Doc\n", ["one", "two"]))
    requests = sent[0]["requests"]
    assert [r["content"] for r in requests] == [
        {"parts": [{"text": "title: My Doc | text: one"}]},
        {"parts": [{"text": "title: My Doc | text: two"}]},
    ]
    assert all(r["model"] == "models/test-model" for r in requests)
    assert all(r["embedContentConfig"] == {"outputDimensionality": DIM} for r in requests)


def test_query_uses_the_search_prefix():
    sent: list[dict] = []
    vector = run(fake_gemini(sent), lambda e: e.embed_query("What is it?"))
    assert len(vector) == DIM
    text = sent[0]["requests"][0]["content"]["parts"][0]["text"]
    assert text == "task: search result | query: What is it?"


def test_no_texts_means_no_request():
    sent: list[dict] = []
    assert run(fake_gemini(sent), lambda e: e.embed_documents("Doc", [])) == []
    assert sent == []


@pytest.mark.parametrize(
    ("response", "error"),
    [
        # The failure the separate Content objects avoid: one combined vector.
        (httpx.Response(200, json={"embeddings": [{"values": [0.5] * DIM}]}), ProviderError),
        (httpx.Response(200, json={"embeddings": [{"values": [0.5]}] * 2}), ProviderError),
        (httpx.Response(200, json={"unexpected": True}), ProviderError),
        (httpx.Response(500), ProviderError),
        (httpx.Response(429), ProviderRateLimited),
    ],
    ids=["too-few", "wrong-dimensions", "bad-shape", "server-error", "rate-limited"],
)
def test_bad_responses_raise(response, error):
    with pytest.raises(error):
        run(lambda request: response, lambda e: e.embed_documents("Doc", ["one", "two"]))
