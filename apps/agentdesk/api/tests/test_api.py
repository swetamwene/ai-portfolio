"""Sessions, limits, errors and the other things around the agent."""

import json
from pathlib import Path

from app import limits
from app.config import Settings
from tests.fakes import LOOKUP, REFUNDED_REPLY, REPLY, TRIAGE, Visitor, read_events

ROOT = Path(__file__).resolve().parent.parent


def assert_error(response, status, code):
    assert response.status_code == status, response.text
    error = response.json()["error"]
    assert error["code"] == code
    assert error["request_id"] == response.headers["X-Request-ID"]
    return error["message"]


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_every_ticket_route_needs_a_live_session(client, sql):
    visitor = Visitor(client)
    ticket = visitor.new_ticket()
    run = f"/v1/tickets/{ticket['id']}/run"
    paths = [("GET", "/v1/shop"), ("GET", "/v1/tickets"), ("POST", run)]
    for method, path in paths:
        assert_error(client.request(method, path), 401, "session_expired")
    sql("update agentdesk.sessions set expires_at = now() - interval '1 s'")
    for method, path in paths:
        response = client.request(method, path, headers=visitor.headers)
        assert_error(response, 401, "session_expired")


def test_the_shop_lists_customers_orders_and_samples(client):
    shop = Visitor(client).get("/shop").json()
    assert [c["id"] for c in shop["customers"]] == [f"C-10{n}" for n in range(1, 7)]
    orders = {o["id"]: c["id"] for c in shop["customers"] for o in c["orders"]}
    assert len(orders) == 12
    customers = {c["id"] for c in shop["customers"]}
    assert all(sample["customer_id"] in customers for sample in shop["samples"])


def test_ticket_input_is_checked(client):
    visitor = Visitor(client)
    good = {"customer_id": "C-101", "subject": "Hi", "body": "Hello"}
    bad = [{"subject": "  "}, {"body": ""}, {"body": "x" * 1001}, {"subject": "x" * 121}]
    for change in bad:
        message = assert_error(visitor.post("/tickets", {**good, **change}), 422, "invalid_request")
        assert "xxx" not in message  # never echoes the input
    unknown = visitor.post("/tickets", {**good, "customer_id": "C-999"})
    assert_error(unknown, 422, "unknown_customer")


def test_a_session_has_a_ticket_limit(client, monkeypatch):
    monkeypatch.setattr(limits, "MAX_TICKETS_PER_SESSION", 1)
    visitor = Visitor(client)
    visitor.new_ticket()
    body = {"customer_id": "C-101", "subject": "Hi", "body": "Hello"}
    assert_error(visitor.post("/tickets", body), 409, "ticket_limit")


def test_a_finished_ticket_does_not_run_again(client, model):
    model.turns = [[TRIAGE], [LOOKUP], [], [REPLY]]
    visitor = Visitor(client)
    ticket = visitor.new_ticket()
    visitor.run(ticket)
    assert_error(visitor.post(f"/tickets/{ticket['id']}/run"), 409, "already_done")


def test_a_run_in_progress_is_not_started_twice_until_its_lease_runs_out(client, model, sql):
    visitor = Visitor(client)
    ticket = visitor.new_ticket()
    sql(
        """update agentdesk.runs set state = 'running', lease_token = gen_random_uuid(),
           lease_until = now() + interval '1 minute'"""
    )
    assert_error(visitor.post(f"/tickets/{ticket['id']}/run"), 409, "already_running")
    # The server that held the lease died.
    sql("update agentdesk.runs set lease_until = now() - interval '1 s'")
    model.turns = [[TRIAGE], [LOOKUP], [], [REPLY]]
    assert visitor.run(ticket)[-1]["type"] == "run_finished"


def test_a_request_that_lost_its_lease_writes_nothing_more(client, model, sql):
    visitor = Visitor(client)
    ticket = visitor.new_ticket()
    complete = model.complete

    async def taken_over(*args):
        if len(model.requests) == 1:  # someone else claims the run during the second call
            sql("update agentdesk.runs set lease_token = gen_random_uuid()")
        return await complete(*args)

    model.complete = taken_over
    model.turns = [[TRIAGE], [LOOKUP], [], [REPLY]]
    events = visitor.run(ticket)
    assert events[-1]["type"] == "step_started"  # then silence: the new owner reports
    assert sql("select state from agentdesk.runs") == [("running",)]


def test_the_trace_adds_up_the_cost(client, model):
    visitor = Visitor(client)
    ticket, approval = visitor.ticket_waiting_for_approval(model, [REFUNDED_REPLY])
    trace = visitor.get(f"/runs/{ticket['run_id']}/trace").json()
    assert trace["approval"]["id"] == approval and trace["approval"]["decision"] is None
    read_events(visitor.decide(approval, "approved"))

    trace = visitor.get(f"/runs/{ticket['run_id']}/trace").json()
    totals = trace["totals"]
    # Five calls of 1,000 tokens in and 100 out, at $0.30 and $2.50 per million.
    assert (totals["model_calls"], totals["tokens_in"], totals["tokens_out"]) == (5, 5000, 500)
    assert round(totals["cost_usd"], 6) == 0.00275
    assert trace["approval"]["decision"] == "approved"
    assert trace["ticket"]["outcome"] == "refunded"


def test_burst_daily_and_shared_limits(client, counter):
    visitor = Visitor(client)
    ticket = visitor.new_ticket()
    path = f"/tickets/{ticket['id']}/run"
    for key in ("run:ip:", "run:ipday:", "run:day:"):
        counter.counts = {}
        visitor.post("/approvals/00000000-0000-0000-0000-000000000000", {"decision": "approved"})
        assert not any(key in name for name in counter.counts)
    for kind, count in (("ip", limits.RATES["run"].per_ip), ("day", limits.RATES["run"].per_day)):
        counter.counts = CountFrom(kind, count)
        response = visitor.post(path)
        assert_error(response, 429, "rate_limited")
        assert int(response.headers["Retry-After"]) > 0
    counter.broken = True  # no limits means no service
    assert_error(visitor.post(path), 503, "limits_unavailable")


class CountFrom(dict):
    """Counts as if one kind of limit had already been used up."""

    def __init__(self, kind, used):
        self.kind, self.used = f":{kind}:", used

    def get(self, key, default=0):
        return self.used if self.kind in key else default


def test_the_daily_cleanup_deletes_everything_an_expired_visitor_made(client, model, sql):
    old, fresh = Visitor(client), Visitor(client)
    _, approval = old.ticket_waiting_for_approval(model, [REFUNDED_REPLY])
    old.decide(approval, "approved")
    sql(
        """update agentdesk.sessions set expires_at = now() - interval '1 s'
           where token_hash = (select session_hash from agentdesk.tickets)"""
    )
    fresh.new_ticket()
    assert_error(client.get("/v1/cron/daily"), 401, "unauthorized")
    wrong = client.get("/v1/cron/daily", headers={"Authorization": "Bearer nope"})
    assert_error(wrong, 401, "unauthorized")
    response = client.get("/v1/cron/daily", headers={"Authorization": "Bearer s3cret"})
    assert response.json() == {"deleted_sessions": 1}
    for table in ("events", "approvals", "refunds"):
        assert sql(f"select count(*) from agentdesk.{table}") == [(0,)]
    for table in ("checkpoints", "checkpoint_blobs", "checkpoint_writes"):
        assert sql(f"select count(*) from agentdesk.{table}") == [(0,)]
    assert sql("select count(*) from agentdesk.tickets") == [(1,)]


def test_no_cron_secret_means_nobody_can_run_it(shop_database):
    from fastapi.testclient import TestClient

    from app.main import create_app

    client = TestClient(create_app(Settings(database_url=shop_database, cron_secret="")))
    response = client.get("/v1/cron/daily", headers={"Authorization": "Bearer "})
    assert_error(response, 401, "unauthorized")


def test_cors_allows_only_the_web_app_and_localhost():
    from fastapi.testclient import TestClient

    from app.main import create_app

    client = TestClient(create_app(Settings(web_origin="https://a.example/, https://b.example")))
    for origin, allowed in [
        ("https://a.example", True),
        ("https://b.example", True),
        ("http://localhost:3000", True),
        ("https://evil.example", False),
    ]:
        response = client.get("/health", headers={"Origin": origin})
        assert (response.headers.get("access-control-allow-origin") == origin) is allowed


def test_time_limits_fit_inside_each_other():
    config = json.loads((ROOT / "vercel.json").read_text(encoding="utf-8"))
    function = config["functions"]["app/main.py"]["maxDuration"]
    assert limits.RUN_SECONDS < function < limits.LEASE_SECONDS
