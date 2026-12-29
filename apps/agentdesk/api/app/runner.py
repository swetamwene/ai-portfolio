"""Runs a ticket's graph from wherever it stands, and turns what happens into saved events.

Starting, continuing after a crash and resuming after a decision are the same loop: read the
saved position, take the next stretch, repeat. Nothing is remembered between requests except
what is in Postgres.
"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import aclosing

from langgraph.types import Command

from app import limits
from app.checkpointer import Checkpointer
from app.db import Database, connect
from app.graph import Context, build_graph
from app.logs import get_logger
from app.providers.base import ChatModel, ProviderError, ProviderRateLimited
from app.repository import LeaseLost, Repository, Run

log = get_logger()


async def run_ticket(
    db: Database, model: ChatModel, model_name: str, session: str, run: Run, request_id: str
) -> AsyncIterator[dict]:
    """Yield each event after it is saved. The last one is approval_requested, run_finished or
    run_stopped."""
    repo = Repository(db)
    totals = {"model_calls": 0, "tokens_in": 0, "tokens_out": 0, "cost_usd": 0.0}
    log_extra = {"request_id": request_id, "run_id": str(run.id)}
    ended = False
    problem = None
    try:
        # aclosing: when we stop early, LangGraph must end its own tasks before we use the
        # shared connection again. A plain "async for" would leave them running.
        steps = _steps(db, repo, model, model_name, session, run)
        async with asyncio.timeout(limits.RUN_SECONDS), aclosing(steps):
            async for event in steps:
                if event["type"] == "model_call":
                    _add_up(totals, event["payload"])
                ended = event["type"] in ("approval_requested", "run_finished")
                yield event
    except LeaseLost:
        ended = True  # another request owns the run now and reports on it
        log.warning("lease lost", extra=log_extra)
    except ProviderRateLimited as exc:
        log.warning(str(exc), extra=log_extra)
        problem = ("model_rate_limited", "The model's free quota is used up for now.")
    except ProviderError:
        log.exception("model failed", extra=log_extra)
        problem = ("model_unavailable", "The model service failed.")
    except TimeoutError:
        problem = ("time_limit", "This took too long.")
    except Exception:
        log.exception("run failed", extra=log_extra)
        problem = ("internal_error", "Something went wrong.")
    finally:
        if not ended and problem is None:
            # The visitor closed the page. shield: this request is already being cancelled.
            stop = _stop(db, run, "disconnected", "The page was closed.")
            await asyncio.shield(asyncio.ensure_future(stop))
        log.info("run", extra={**log_extra, **totals})
    if problem:
        yield await _stop(db, run, *problem)


async def _steps(
    db: Database, repo: Repository, model: ChatModel, model_name: str, session: str, run: Run
) -> AsyncIterator[dict]:
    graph = build_graph().compile(checkpointer=Checkpointer(db))
    config = {"configurable": {"thread_id": run.thread_id}, "recursion_limit": 30}
    context = Context(repo, model, model_name, session)

    while True:
        saved = await graph.aget_state(config)
        if saved.interrupts:
            proposal = saved.interrupts[0].value
            decision = await repo.get_decision(run, proposal["approval_id"])
            if decision is None:
                yield await repo.pause_run(run, proposal)
                return
            yield await repo.add_event(run, "approval_decided", "approval", decision)
            next_input = Command(resume=decision)
        elif saved.next:  # a step was cut off: run it again from its checkpoint
            next_input = None
        elif saved.values.get("outcome"):
            yield await repo.finish_run(run, saved.values["outcome"], saved.values.get("reply"))
            return
        else:  # nothing saved yet
            next_input = {
                "customer_id": run.customer_id,
                "subject": run.subject,
                "body": run.body,
                "model_calls": 0,
            }
        # durability="sync": a step's result is saved before the next step starts.
        stream = graph.astream(
            next_input,
            config,
            context=context,
            stream_mode=["tasks", "custom"],
            durability="sync",
            version="v2",
        )
        async with aclosing(stream):
            async for part in stream:
                data = part["data"]
                if part["type"] == "custom":
                    yield await repo.add_event(run, data["type"], data["node"], data["payload"])
                elif "input" in data:  # a step starts; its end is a part with "result" instead
                    yield await repo.add_event(run, "step_started", data["name"], {})
                elif not data.get("interrupts") and not data.get("error"):
                    yield await repo.add_event(run, "step_finished", data["name"], {})


async def _stop(db: Database, run: Run, code: str, message: str) -> dict:
    """Save that the run stopped, on a new connection.

    A cancelled request may have been cut off in the middle of a transaction. Its connection is
    then unusable and may still hold locks, so it is closed first.
    """
    try:
        await db.close()
        async with connect(db.url) as fresh:
            return await Repository(fresh).stop_run(run, code, message)
    except Exception:
        # Not even this could be saved. The lease runs out, and the run can then be claimed.
        log.exception("could not stop run", extra={"run_id": str(run.id)})
        payload = {"code": code, "message": message}
        return {"seq": 0, "node": None, "type": "run_stopped", "payload": payload}


def _add_up(totals: dict, call: dict) -> None:
    totals["model_calls"] += 1
    totals["tokens_in"] += call["tokens_in"]
    totals["tokens_out"] += call["tokens_out"]
    totals["cost_usd"] = round(totals["cost_usd"] + (call["cost_usd"] or 0), 8)
