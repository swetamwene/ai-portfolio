"""Gemini tool calling over REST (generateContent)."""

import asyncio
import re
import time
from dataclasses import replace

import httpx

from app.providers.base import ProviderError, ProviderRateLimited, Reply, Tool, ToolCall, Usage

BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
ATTEMPTS = 3
MAX_WAIT = 20.0  # seconds; a longer wait means the daily quota, where waiting does not help
# The model produced a broken tool call. Asking again usually works.
RETRY_FINISH = {"MALFORMED_FUNCTION_CALL", "UNEXPECTED_TOOL_CALL"}


class GeminiChatModel:
    def __init__(
        self, client: httpx.AsyncClient, api_key: str, model: str, max_output_tokens: int
    ) -> None:
        self._client = client
        self._headers = {"x-goog-api-key": api_key}  # a header, so it stays out of URLs
        self._url = f"{BASE_URL}/models/{model}:generateContent"
        self._max_output_tokens = max_output_tokens

    async def complete(
        self, system: str, messages: list[dict], tools: list[Tool], must_call: bool
    ) -> Reply:
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": to_contents(messages),
            "tools": [
                {
                    "functionDeclarations": [
                        {
                            "name": tool.name,
                            "description": tool.description,
                            "parametersJsonSchema": tool.args.model_json_schema(),
                        }
                        for tool in tools
                    ]
                }
            ],
            "toolConfig": {"functionCallingConfig": {"mode": "ANY" if must_call else "AUTO"}},
            "generationConfig": {"maxOutputTokens": self._max_output_tokens},
        }
        for attempt in range(1, ATTEMPTS + 1):
            last = attempt == ATTEMPTS
            started = time.perf_counter()
            try:
                response = await self._client.post(
                    self._url, headers=self._headers, json=body, timeout=30
                )
            except httpx.HTTPError as exc:
                raise ProviderError(f"model request failed: {type(exc).__name__}") from exc

            if response.status_code == 429:
                wait = retry_delay(response)
                if last or wait > MAX_WAIT:
                    raise ProviderRateLimited(f"model quota reached: {quota_name(response)}")
                await asyncio.sleep(wait)
            elif response.status_code in (500, 503) and not last:
                await asyncio.sleep(attempt)
            elif response.status_code != 200:
                raise ProviderError(f"model returned HTTP {response.status_code}")
            else:
                reply, finish_reason = read_reply(response)
                if reply is not None:
                    elapsed = round((time.perf_counter() - started) * 1000)
                    return replace(reply, latency_ms=elapsed)
                if last or finish_reason not in RETRY_FINISH:
                    raise ProviderError(f"model stopped early: {finish_reason}")
        raise AssertionError("unreachable")


def to_contents(messages: list[dict]) -> list[dict]:
    contents: list[dict] = []
    previous = None
    for message in messages:
        role = message["role"]
        if role == "user":
            contents.append({"role": "user", "parts": [{"text": message["text"]}]})
        elif role == "model":
            contents.append(message["raw"])  # holds the thought signatures Gemini wants back
        else:
            answer = {"id": message["id"], "name": message["name"], "response": message["result"]}
            if previous != "tool":  # the answers to one model turn go back together
                contents.append({"role": "user", "parts": []})
            contents[-1]["parts"].append({"functionResponse": answer})
        previous = role
    return contents


def read_reply(response: httpx.Response) -> tuple[Reply | None, str]:
    """The reply, or None and the reason if there is nothing usable in it."""
    try:
        data = response.json()
        candidate = (data.get("candidates") or [{}])[0]
        reason = candidate.get("finishReason") or str(
            data.get("promptFeedback", {}).get("blockReason", "no answer")
        )
        content = candidate.get("content") or {}
        if reason != "STOP" or not content.get("parts"):
            return None, reason
        counts = data.get("usageMetadata", {})
        calls = [
            ToolCall(call.get("id") or f"call-{n}", call["name"], call.get("args") or {})
            for n, part in enumerate(content["parts"])
            if (call := part.get("functionCall"))
        ]
        usage = Usage(
            counts.get("promptTokenCount", 0),
            counts.get("candidatesTokenCount", 0) + counts.get("thoughtsTokenCount", 0),
        )
        return Reply({"role": "model", "parts": content["parts"]}, calls, usage), reason
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise ProviderError("model response had an unexpected shape") from exc


def retry_delay(response: httpx.Response) -> float:
    """Seconds to wait, from Google's RetryInfo ("retryDelay": "17s")."""
    match = re.search(r'"retryDelay":\s*"([\d.]+)s"', response.text)
    return float(match[1]) + 0.5 if match else 5.0


def quota_name(response: httpx.Response) -> str:
    """Which quota was reached and its size, for the log. Google names it in the error."""
    found = re.findall(r'"(?:quotaId|quotaValue)":\s*"([\w-]+)"', response.text)
    return " ".join(found) or "not named"
