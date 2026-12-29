"""The Gemini client against recorded response shapes. No network."""

import asyncio
import json

import httpx
import pytest

from app.pricing import cost_usd
from app.providers import gemini
from app.providers.base import ProviderError, ProviderRateLimited, Usage
from app.tools import GET_ORDER

PARTS = [
    {
        "functionCall": {"name": "get_order", "args": {"order_id": "O-1"}, "id": "c1"},
        "thoughtSignature": "sig",
    }
]
USAGE = {"promptTokenCount": 10, "candidatesTokenCount": 4, "thoughtsTokenCount": 3}


def answer(parts=PARTS, reason="STOP"):
    candidate = {"content": {"role": "model", "parts": parts}, "finishReason": reason}
    return httpx.Response(200, json={"candidates": [candidate], "usageMetadata": USAGE})


@pytest.fixture
def ask(monkeypatch):
    waits = []

    async def no_sleep(seconds):
        waits.append(seconds)

    monkeypatch.setattr(gemini.asyncio, "sleep", no_sleep)

    def run(responses, messages=None, must_call=True):
        sent = []

        def handler(request):
            sent.append(request)
            return responses[len(sent) - 1]

        async def go():
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                model = gemini.GeminiChatModel(client, "key", "m", 100)
                messages_in = messages or [{"role": "user", "text": "hi"}]
                return await model.complete("system", messages_in, [GET_ORDER], must_call)

        run.sent, run.waits = sent, waits
        return asyncio.run(go())

    return run


def test_reads_calls_and_counts_thinking_as_output(ask):
    reply = ask([answer()])
    assert (reply.calls[0].name, reply.calls[0].args) == ("get_order", {"order_id": "O-1"})
    assert reply.usage == Usage(10, 7)
    body = json.loads(ask.sent[0].content)
    assert body["toolConfig"]["functionCallingConfig"]["mode"] == "ANY"
    [tool] = body["tools"][0]["functionDeclarations"]
    assert tool["parametersJsonSchema"]["required"] == ["order_id"]
    assert "key" not in str(ask.sent[0].url)


def test_the_model_turn_goes_back_unchanged_with_all_its_answers_together(ask):
    first = ask([answer()])
    result = {"role": "tool", "id": "c1", "name": "get_order", "result": {"item": "Lamp"}}
    history = [{"role": "user", "text": "hi"}, {"role": "model", "raw": first.raw}, result, result]
    ask([answer()], history, must_call=False)
    contents = json.loads(ask.sent[0].content)["contents"]
    assert contents[1] == {"role": "model", "parts": PARTS}  # signature included
    assert len(contents) == 3
    assert contents[2]["parts"][0]["functionResponse"] == {
        "id": "c1",
        "name": "get_order",
        "response": {"item": "Lamp"},
    }


def test_short_waits_are_waited_out(ask):
    limited = httpx.Response(429, json={"error": {"details": [{"retryDelay": "7s"}]}})
    assert ask([limited, httpx.Response(503), answer()]).calls
    assert ask.waits == [7.5, 2]


def test_a_long_wait_or_repeated_limit_gives_up(ask):
    quota = {"quotaId": "PerDay-FreeTier", "quotaValue": "500"}
    details = [{"violations": [quota]}, {"retryDelay": "3600s"}]
    slow = httpx.Response(429, json={"error": {"details": details}})
    with pytest.raises(ProviderRateLimited, match="PerDay-FreeTier 500"):
        ask([slow])
    with pytest.raises(ProviderRateLimited):
        ask([httpx.Response(429, json={})] * 3)


def test_broken_answers(ask):
    assert ask([answer([], "MALFORMED_FUNCTION_CALL"), answer()]).calls
    for bad in (
        answer(reason="MAX_TOKENS"),
        httpx.Response(200, json={"promptFeedback": {"blockReason": "SAFETY"}}),
        httpx.Response(200, text="not json"),
        httpx.Response(400, json={}),
    ):
        with pytest.raises(ProviderError):
            ask([bad])


def test_cost_is_unknown_for_a_model_without_a_price():
    assert cost_usd("gemini-3.5-flash-lite", Usage(1_000_000, 1_000_000)) == pytest.approx(2.80)
    assert cost_usd("other", Usage(1, 1)) is None
