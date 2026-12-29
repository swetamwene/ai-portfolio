"""Runs that end early. These drive the runner directly, because the test client cannot hang up."""

import asyncio
import hashlib
from uuid import UUID

import pytest

from app import limits, runner
from app.db import connect
from app.repository import Repository
from tests.conftest import URL
from tests.fakes import LOOKUP, REPLY, TRIAGE, Visitor


def start(visitor, ticket, model, consume):
    """Claim the ticket's run and hand its event stream to `consume`."""
    session = hashlib.sha256(visitor.headers["X-Session-Token"].encode()).hexdigest()

    async def go():
        async with connect(URL) as db:
            run = await Repository(db).claim_run(session, UUID(ticket["id"]), limits.LEASE_SECONDS)
            await consume(runner.run_ticket(db, model, "test", session, run, "request"))

    asyncio.run(go())


def block_on_call(model, number, reached):
    """Make the model hang on its nth call, as a slow service would."""
    complete = model.complete

    async def slow(*args):
        if len(model.requests) == number - 1:
            reached.set()
            await asyncio.sleep(60)
        return await complete(*args)

    model.complete = slow
    return complete


@pytest.mark.parametrize("how", ["cancelled", "closed"])
def test_closing_the_page_stops_the_run_and_it_can_be_continued(client, model, sql, how):
    visitor = Visitor(client)
    ticket = visitor.new_ticket()
    model.turns = [[TRIAGE], [LOOKUP], [], [REPLY]]
    original = model.complete

    async def consume(events):
        if how == "closed":  # the server stops asking for events
            async for event in events:
                if event["type"] == "tool_result":
                    break
            await events.aclose()
            return
        reached = asyncio.Event()  # the request is cancelled while the model is thinking
        block_on_call(model, 2, reached)
        task = asyncio.ensure_future(drain(events))
        await reached.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    start(visitor, ticket, model, consume)
    assert sql("select state, lease_token from agentdesk.runs") == [("stopped", None)]
    [(last,)] = sql("select payload ->> 'code' from agentdesk.events order by seq desc limit 1")
    assert last == "disconnected"

    model.complete = original
    model.turns = [[LOOKUP], [], [REPLY]]  # triage was saved, the lookup was cut off
    assert visitor.run(ticket)[-1]["payload"]["outcome"] == "replied"


def test_a_run_that_takes_too_long_stops_at_a_checkpoint(client, model, sql, monkeypatch):
    monkeypatch.setattr(limits, "RUN_SECONDS", 0.3)
    visitor = Visitor(client)
    ticket = visitor.new_ticket()
    model.turns = [[TRIAGE]]
    seen = []

    async def consume(events):
        block_on_call(model, 2, asyncio.Event())
        seen.extend([event async for event in events])

    start(visitor, ticket, model, consume)
    assert seen[-1]["payload"]["code"] == "time_limit"
    assert sql("select state from agentdesk.runs") == [("stopped",)]


async def drain(events):
    async for _ in events:
        pass
