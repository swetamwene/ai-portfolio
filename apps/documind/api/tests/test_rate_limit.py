import asyncio
import json

import httpx
import pytest
from fakes import FakeCounter
from test_documents import LONG_TEXT, World, code

from app.errors import ApiError
from app.limits import CHUNKS_PER_DAY, CHUNKS_PER_IP_DAY, INGEST_BATCH, RATES
from app.providers.base import ProviderRateLimited
from app.rate_limit import CounterError, UpstashCounter, check_ip, count_shared


def attempt(counter, ip="1.1.1.1", now=1000.0, action="ask"):
    """What a served request does: the IP check, then the shared count."""

    async def go():
        await check_ip(counter, action, ip, now)
        await count_shared(counter, action, now)

    try:
        asyncio.run(go())
    except ApiError as exc:
        return exc
    return None


def shared(counter, action="ask"):
    return sum(v for k, v in counter.counts.items() if f":{action}:day:" in k)


def test_per_ip_limit_and_window_reset():
    counter = FakeCounter()
    assert all(attempt(counter) is None for _ in range(RATES["ask"].per_ip))
    error = attempt(counter)
    assert (error.status, error.headers["Retry-After"]) == (429, "20")  # 1000 % 60 = 40
    assert attempt(counter, ip="2.2.2.2") is None
    assert attempt(counter, now=1020.0) is None


def test_one_ip_is_stopped_by_its_daily_limit():
    counter = FakeCounter()
    # A new burst window every minute, as a patient script would do.
    results = [attempt(counter, now=1000.0 + 60 * n) for n in range(RATES["ask"].per_day)]
    assert sum(r is None for r in results) == RATES["ask"].per_ip_day == 30
    assert shared(counter) == 30
    assert attempt(counter, ip="2.2.2.2") is None  # others still get through
    assert attempt(counter, now=1000.0 + 86_400) is None  # and it resets the next day


@pytest.mark.parametrize("action", RATES)
def test_every_daily_ip_limit_is_well_below_the_shared_one(action):
    rate = RATES[action]
    assert rate.per_ip_day > 0
    if rate.per_day is not None:
        assert rate.per_ip_day * 4 <= rate.per_day
    assert CHUNKS_PER_IP_DAY * 4 <= CHUNKS_PER_DAY


def test_blocked_requests_do_not_use_up_the_daily_cap():
    counter = FakeCounter()
    for _ in range(50):
        attempt(counter)
    assert shared(counter) == RATES["ask"].per_ip


def test_daily_cap_covers_all_visitors():
    counter = FakeCounter()
    results = [attempt(counter, ip=str(n)) for n in range(RATES["ask"].per_day + 1)]
    assert results[-2] is None and results[-1].status == 429


@pytest.mark.parametrize("headers", [{}, {"X-Session-Token": "made-up"}, "expired"])
@pytest.mark.parametrize(
    ("path", "body", "action"),
    [
        ("/v1/ask", {"question": "q"}, "ask"),
        ("/v1/uploads", {"name": "a.txt", "size": 1}, "upload"),
        (f"/v1/documents/{'0' * 32}/ingest", None, "chunks"),
    ],
)
def test_bad_sessions_never_touch_the_shared_count(headers, path, body, action):
    world = World()
    if headers == "expired":
        headers = world.visitor()
        world.repo.expire_all()
    response = world.client.post(path, json=body, headers=headers)
    assert response.status_code == 401
    assert shared(world.counter, action) == 0
    assert any(":ip:" in k and ":session:" not in k for k in world.counter.counts)


@pytest.mark.parametrize(
    ("path", "body", "action", "status"),
    [
        ("/v1/uploads", {"name": "a.exe", "size": 1}, "upload", 415),
        ("/v1/ask", {"question": ""}, "ask", 422),
    ],
)
def test_rejected_requests_never_touch_the_shared_count(path, body, action, status):
    world = World()
    assert world.client.post(path, json=body, headers=world.visitor()).status_code == status
    assert shared(world.counter, action) == 0


def test_ingestion_is_counted_in_chunks():
    world = World()
    me = world.visitor()
    document_id = world.upload(me, data=LONG_TEXT)
    while (body := world.ingest(me, document_id).json())["status"] == "processing":
        pass
    assert body["chunks_total"] > INGEST_BATCH
    assert shared(world.counter, "chunks") == body["chunks_total"]
    world.ingest(me, document_id)  # already done: embeds nothing, costs nothing
    assert shared(world.counter, "chunks") == body["chunks_total"]


@pytest.mark.parametrize("kind", ["ipday", "day"])
def test_chunk_limits_stop_ingestion_before_embedding(kind):
    world = World()
    me = world.visitor()
    document_id = world.upload(me, data=LONG_TEXT)
    world.ingest(me, document_id)
    [key] = [k for k in world.counter.counts if f":chunks:{kind}:" in k]
    world.counter.counts[key] = CHUNKS_PER_IP_DAY if kind == "ipday" else CHUNKS_PER_DAY
    before, calls = dict(world.counter.counts), len(world.embedder.calls)
    response = world.ingest(me, document_id)
    assert (response.status_code, code(response)) == (429, "rate_limited")
    assert len(world.embedder.calls) == calls
    chunks = {k: v for k, v in world.counter.counts.items() if ":chunks:" in k}
    assert chunks == {k: v for k, v in before.items() if ":chunks:" in k}
    assert next(iter(world.repo.docs.values()))["lease"] is None


def test_a_failed_embedding_gives_the_chunks_back():
    world = World()
    me = world.visitor()
    document_id = world.upload(me)
    world.embedder.error = ProviderRateLimited("quota")
    assert world.ingest(me, document_id).status_code == 429
    assert shared(world.counter, "chunks") == 0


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
        assert json.loads(request.content) == [["INCRBY", "k", 1], ["EXPIRE", "k", 60, "NX"]]
        return httpx.Response(200, json=[{"result": 3}, {"result": 1}])

    assert upstash(handler) == 3


@pytest.mark.parametrize(
    "response", [httpx.Response(500), httpx.Response(200, json=[{"error": "x"}])]
)
def test_upstash_failure(response):
    with pytest.raises(CounterError):
        upstash(lambda request: response)
