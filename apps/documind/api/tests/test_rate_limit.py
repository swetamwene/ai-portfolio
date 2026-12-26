import asyncio
import json

import httpx
import pytest
from fakes import FakeCounter
from test_documents import World, code

from app.errors import ApiError
from app.limits import RATES
from app.rate_limit import CounterError, UpstashCounter, check


def attempt(counter, ip="1.1.1.1", now=1000.0, action="ask"):
    try:
        asyncio.run(check(counter, action, ip, now))
    except ApiError as exc:
        return exc
    return None


def test_per_ip_limit_and_window_reset():
    counter = FakeCounter()
    assert all(attempt(counter) is None for _ in range(RATES["ask"].per_ip))
    error = attempt(counter)
    assert (error.status, error.headers["Retry-After"]) == (429, "20")  # 1000 % 60 = 40
    assert attempt(counter, ip="2.2.2.2") is None
    assert attempt(counter, now=1020.0) is None


def test_blocked_requests_do_not_use_up_the_daily_cap():
    counter = FakeCounter()
    for _ in range(50):
        attempt(counter)
    [daily] = [v for k, v in counter.counts.items() if ":day:" in k]
    assert daily == RATES["ask"].per_ip


def test_daily_cap_covers_all_visitors():
    counter = FakeCounter()
    results = [attempt(counter, ip=str(n)) for n in range(RATES["ask"].per_day + 1)]
    assert results[-2] is None and results[-1].status == 429


def test_keys_are_prefixed_and_hold_no_raw_ip():
    counter = FakeCounter()
    attempt(counter, ip="203.0.113.7")
    assert all(k.startswith("documind:") and "203.0.113.7" not in k for k in counter.counts)


def test_redis_down_refuses():
    counter = FakeCounter()
    counter.broken = True
    assert attempt(counter).status == 503


@pytest.mark.parametrize(
    ("method_path", "body", "action"),
    [
        ("/v1/sessions", None, "session"),
        ("/v1/uploads", {"name": "a.txt", "size": 1}, "upload"),
        ("/v1/documents/00000000-0000-0000-0000-000000000000/ingest", None, "ingest"),
        ("/v1/ask", {"question": "q"}, "ask"),
    ],
)
def test_every_costly_route_is_limited_before_anything_happens(method_path, body, action):
    world = World()
    world.counter.broken = True
    response = world.client.post(method_path, json=body)
    assert (response.status_code, code(response)) == (503, "limits_unavailable")
    assert world.repo.sessions == {} and world.embedder.calls == []


@pytest.mark.parametrize(("vercel", "distinct"), [("", 1), ("1", 3)])
def test_forwarded_header_is_trusted_only_on_vercel(vercel, distinct):
    world = World()
    world.client.app.state.settings.vercel = vercel
    for n in range(3):
        world.client.post("/v1/sessions", headers={"X-Forwarded-For": f"9.9.9.{n}"})
    assert len([k for k in world.counter.counts if ":ip:" in k]) == distinct


def upstash(handler):
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await UpstashCounter(client, "https://r.example/", "tok").increment("k", 60)

    return asyncio.run(go())


def test_upstash_request():
    def handler(request):
        assert str(request.url) == "https://r.example/pipeline"
        assert request.headers["authorization"] == "Bearer tok"
        assert json.loads(request.content) == [["INCR", "k"], ["EXPIRE", "k", 60, "NX"]]
        return httpx.Response(200, json=[{"result": 3}, {"result": 1}])

    assert upstash(handler) == 3


@pytest.mark.parametrize(
    "response", [httpx.Response(500), httpx.Response(200, json=[{"error": "x"}])]
)
def test_upstash_failure(response):
    with pytest.raises(CounterError):
        upstash(lambda request: response)
