"""The promises the project makes about money."""

import threading

import pytest

from tests.fakes import LOOKUP, REFUND, REFUNDED_REPLY, REPLY, TRIAGE, Visitor, read_events, types


def refunds(sql):
    return sql("select order_id, amount_cents from agentdesk.refunds")


def test_the_run_pauses_and_refunds_nothing_before_a_decision(client, model, sql):
    visitor = Visitor(client)
    model.script_refund()
    ticket = visitor.new_ticket()
    events = visitor.run(ticket)

    assert events[-1]["type"] == "approval_requested"
    assert events[-1]["payload"]["amount_cents"] == 6400
    assert refunds(sql) == []
    [listed] = visitor.get("/tickets").json()
    assert (listed["status"], listed["run_state"]) == ("waiting", "waiting")
    # Asking to run it again does not get past the person.
    again = visitor.post(f"/tickets/{ticket['id']}/run")
    assert (again.status_code, again.json()["error"]["code"]) == (409, "waiting_for_approval")
    assert refunds(sql) == []


def test_approving_issues_one_refund_and_the_agent_tells_the_customer(client, model, sql):
    visitor = Visitor(client)
    ticket, approval = visitor.ticket_waiting_for_approval(model, [REFUNDED_REPLY])
    events = read_events(visitor.decide(approval, "approved"))

    assert types(events)[0] == "approval_decided"
    [paid] = [e["payload"] for e in events if e["type"] == "refund"]
    assert paid == {"status": "issued", "order_id": "O-1001", "amount": "$64.00"}
    assert events[-1]["payload"] == {"outcome": "refunded", "reply": "Your refund is on its way."}
    assert refunds(sql) == [("O-1001", 6400)]
    assert visitor.get("/tickets").json()[0]["status"] == "resolved"
    # After a decision the agent is no longer offered the refund tool.
    assert model.requests[-1][2] == ["draft_reply"]


def test_rejecting_refunds_nothing_and_the_agent_sees_the_note(client, model, sql):
    visitor = Visitor(client)
    _, approval = visitor.ticket_waiting_for_approval(model, [REPLY])
    events = read_events(visitor.decide(approval, "rejected", "Ask for a photo first"))

    assert events[-1]["payload"]["outcome"] == "refund_rejected"
    assert refunds(sql) == []
    answer = model.requests[-1][1][-1]
    assert answer["result"] == {
        "status": "rejected",
        "result": "This refund will not be paid.",
        "note_from_person": "Ask for a photo first",
    }


def test_after_a_rejection_the_reply_may_not_promise_the_refund(client, model, sql):
    visitor = Visitor(client)
    _, approval = visitor.ticket_waiting_for_approval(model, [REFUNDED_REPLY], [REPLY])
    events = read_events(visitor.decide(approval, "rejected"))

    first, second = [e["payload"] for e in events if e["type"] == "review"]
    assert not first["allowed"] and "must not say or promise" in first["problem"]
    assert second["allowed"]
    assert events[-1]["payload"] == {
        "outcome": "refund_rejected",
        "reply": "Hello from the shop.",
    }
    assert refunds(sql) == []


def test_a_second_decision_does_nothing(client, model, sql):
    visitor = Visitor(client)
    _, approval = visitor.ticket_waiting_for_approval(model, [REFUNDED_REPLY])
    visitor.decide(approval, "approved")
    for decision in ("approved", "rejected"):
        response = visitor.decide(approval, decision)
        assert response.status_code == 409
        assert response.json()["error"]["message"] == "This was already approved."
    assert refunds(sql) == [("O-1001", 6400)]
    assert sql("select decision from agentdesk.approvals") == [("approved",)]


def test_two_decisions_at_the_same_moment_refund_once(new_client, model, sql):
    visitor = Visitor(new_client())
    _, approval = visitor.ticket_waiting_for_approval(model, [REFUNDED_REPLY])
    responses = []

    def approve():
        other = Visitor.__new__(Visitor)  # the same visitor in a second browser tab
        other.client, other.headers = new_client(), visitor.headers
        responses.append(other.decide(approval, "approved").status_code)

    threads = [threading.Thread(target=approve) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(responses) == [200, 409, 409, 409]
    assert refunds(sql) == [("O-1001", 6400)]


def test_the_decision_survives_a_cold_start(new_client, model, sql):
    """The app that resumes shares nothing with the app that paused, except Postgres."""
    first = Visitor(new_client())
    _, approval = first.ticket_waiting_for_approval(model, [REFUNDED_REPLY])
    calls_before = len(model.requests)
    first.client = new_client()
    events = read_events(first.decide(approval, "approved"))

    assert events[-1]["payload"]["outcome"] == "refunded"
    assert refunds(sql) == [("O-1001", 6400)]
    # Only the reply was new. Triage, the lookups and the proposal were not repeated.
    assert len(model.requests) == calls_before + 1


def test_a_crash_after_deciding_is_repaired_by_sending_the_decision_again(client, model, sql):
    visitor = Visitor(client)
    _, approval = visitor.ticket_waiting_for_approval(model, [REPLY])
    # The decision was saved, but the server died before the run continued.
    sql(
        "update agentdesk.approvals set decision = 'rejected', decided_at = now() where id = %s",
        approval,
    )
    events = read_events(visitor.decide(approval, "approved"))
    assert events[0]["payload"]["decision"] == "rejected"  # the saved decision wins
    assert events[-1]["payload"]["outcome"] == "refund_rejected"
    assert refunds(sql) == []


def test_a_crash_after_paying_does_not_pay_again(client, model, sql, monkeypatch):
    """The refund is saved, then the step dies before its checkpoint. It has to run again."""
    from app.repository import Repository

    real = Repository.issue_refund
    crashed = []

    async def pay_then_crash(self, approval_id):
        status = await real(self, approval_id)
        if not crashed:
            crashed.append(status)
            raise RuntimeError("the server died here")
        return status

    monkeypatch.setattr(Repository, "issue_refund", pay_then_crash)
    visitor = Visitor(client)
    ticket, approval = visitor.ticket_waiting_for_approval(model, [REFUNDED_REPLY])
    events = read_events(visitor.decide(approval, "approved"))
    assert events[-1]["type"] == "run_stopped"
    assert refunds(sql) == [("O-1001", 6400)]

    events = visitor.run(ticket)  # "Continue"
    [paid] = [e["payload"] for e in events if e["type"] == "refund"]
    assert paid["status"] == "already_issued"
    assert events[-1]["payload"]["outcome"] == "refunded"
    assert refunds(sql) == [("O-1001", 6400)]


def test_two_tickets_cannot_refund_more_than_the_order_cost(client, model, sql):
    visitor = Visitor(client)
    _, first = visitor.ticket_waiting_for_approval(model)
    _, second = visitor.ticket_waiting_for_approval(model)  # both asked before either was paid
    model.turns = [[REFUNDED_REPLY], [REPLY]]
    visitor.decide(first, "approved")
    events = read_events(visitor.decide(second, "approved"))
    [paid] = [e["payload"] for e in events if e["type"] == "refund"]
    assert paid["status"] == "over_order_total"
    assert refunds(sql) == [("O-1001", 6400)]


@pytest.mark.parametrize("decision", [None, "rejected"])
def test_the_database_refuses_to_pay_without_an_approval(client, model, sql, decision):
    """Even if the graph had a bug: the query itself needs an approved approval."""
    import asyncio

    from app.db import connect
    from app.repository import Repository
    from tests.conftest import URL

    visitor = Visitor(client)
    _, approval = visitor.ticket_waiting_for_approval(model)
    if decision:
        sql(
            "update agentdesk.approvals set decision = %s, decided_at = now() where id = %s",
            decision,
            approval,
        )

    async def pay():
        async with connect(URL) as db:
            return await Repository(db).issue_refund(approval)

    assert asyncio.run(pay()) == "not_approved"
    assert refunds(sql) == []


def test_another_visitor_cannot_decide_or_read(client, model, sql):
    owner, other = Visitor(client), Visitor(client)
    ticket, approval = owner.ticket_waiting_for_approval(model)
    assert other.decide(approval, "approved").status_code == 404
    assert other.post(f"/tickets/{ticket['id']}/run").status_code == 404
    assert other.get(f"/runs/{ticket['run_id']}/trace").status_code == 404
    assert other.get("/tickets").json() == []
    assert refunds(sql) == []


def test_refunds_are_private_to_a_visitor(client, model):
    one, two = Visitor(client), Visitor(client)
    _, approval = one.ticket_waiting_for_approval(model, [REFUNDED_REPLY])
    one.decide(approval, "approved")

    def refunded(visitor):
        orders = visitor.get("/shop").json()["customers"][0]["orders"]
        return orders[0]["refunded_cents"]

    assert (refunded(one), refunded(two)) == (6400, 0)
    model.turns = [[TRIAGE], [LOOKUP], [], [REFUND]]
    assert two.run(two.new_ticket())[-1]["type"] == "approval_requested"
