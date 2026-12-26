"""The Gemini streaming endpoint, faked with httpx.MockTransport."""

import asyncio
import json

import httpx
import pytest

from app.providers.base import ProviderError, ProviderRateLimited, Usage
from app.providers.gemini import GeminiGenerator


def sse(*events):
    return httpx.Response(200, text="".join(f"data: {json.dumps(e)}\r\n\r\n" for e in events))


def chunk(text=None, finish=None, **extra):
    parts = [{"text": text}] if text else []
    return {"candidates": [{"content": {"parts": parts}, "finishReason": finish}], **extra}


def collect(response, seen=None):
    def handler(request):
        if seen is not None:
            seen.append(request)
        return response

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            generator = GeminiGenerator(client, "test-key", "test-model", 100)
            return [piece async for piece in generator.stream("rules", "question")]

    return asyncio.run(go())


def test_text_pieces_then_usage():
    seen = []
    counts = {"promptTokenCount": 7, "candidatesTokenCount": 3, "thoughtsTokenCount": 2}
    pieces = collect(sse(chunk("Hel"), chunk("lo", "STOP", usageMetadata=counts)), seen)
    assert pieces == ["Hel", "lo", Usage(7, 5)]
    request = seen[0]
    assert request.url.path.endswith("/models/test-model:streamGenerateContent")
    assert request.url.params["alt"] == "sse" and "key" not in request.url.params
    body = json.loads(request.content)
    assert body["systemInstruction"] == {"parts": [{"text": "rules"}]}
    assert body["generationConfig"] == {"maxOutputTokens": 100}


@pytest.mark.parametrize(
    ("response", "error"),
    [
        (httpx.Response(429), ProviderRateLimited),
        (httpx.Response(500), ProviderError),
        (httpx.Response(200, text="data: not json\n\n"), ProviderError),
        (sse(chunk("cut off", "MAX_TOKENS")), ProviderError),
        (sse(chunk(finish="SAFETY")), ProviderError),
        (sse(chunk("no finish reason")), ProviderError),
    ],
    ids=["quota", "server", "bad-json", "truncated", "blocked", "dropped"],
)
def test_bad_streams_raise(response, error):
    with pytest.raises(error):
        collect(response)
