"""Version 1 routes."""

import hashlib
import json
import secrets
import time
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import StreamingResponse
from psycopg.errors import ForeignKeyViolation

from app import limits
from app.db import Database, connect
from app.errors import ApiError
from app.rate_limit import count_shared, limited
from app.repository import Repository, Run, TicketLimitReached
from app.runner import run_ticket
from app.schemas import (
    CleanupOut,
    CustomerOut,
    DecisionIn,
    EventOut,
    SessionOut,
    ShopOut,
    TicketIn,
    TicketOut,
    Totals,
    TraceOut,
)

router = APIRouter(prefix="/v1")

SAMPLES = json.loads(
    (Path(__file__).resolve().parent.parent / "data" / "samples.json").read_text(encoding="utf-8")
)


async def database(request: Request) -> AsyncIterator[Database]:
    """One connection for the whole request. FastAPI closes it after a stream has ended."""
    async with connect(request.app.state.settings.database_url.get_secret_value()) as db:
        yield db


Db = Annotated[Database, Depends(database)]


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def current_session(
    db: Db, x_session_token: Annotated[str, Header(max_length=100)] = ""
) -> str:
    session = hash_token(x_session_token)
    if not x_session_token or not await Repository(db).session_is_live(session):
        raise ApiError(401, "session_expired", "Your session has expired. Start a new one.")
    return session


Session = Annotated[str, Depends(current_session)]


# Each route has a per-IP limit as a dependency, so it runs before anything else. The shared
# daily count is taken inside the route, once the request is known to be good.
async def _count_shared(request: Request, action: str) -> None:
    await count_shared(request.app.state.counter, action, time.time())


@router.post("/sessions", status_code=201, dependencies=[limited("session")])
async def create_session(request: Request, db: Db) -> SessionOut:
    await _count_shared(request, "session")
    token = secrets.token_urlsafe(32)
    expires_at = await Repository(db).create_session(hash_token(token), limits.SESSION_TTL)
    return SessionOut(token=token, expires_at=expires_at)


@router.get("/shop")
async def get_shop(db: Db, session: Session) -> ShopOut:
    """The made-up customers with their orders, and sample tickets to try."""
    repo = Repository(db)
    customers = [
        CustomerOut(
            **customer,
            orders=[vars(order) for order in await repo.list_orders(session, customer["id"])],
        )
        for customer in await repo.list_customers()
    ]
    return ShopOut(customers=customers, samples=SAMPLES)


@router.post("/tickets", status_code=201, dependencies=[limited("ticket")])
async def create_ticket(request: Request, body: TicketIn, db: Db, session: Session) -> TicketOut:
    await _count_shared(request, "ticket")
    repo = Repository(db)
    try:
        ticket_id = await repo.create_ticket(
            session, body.customer_id, body.subject, body.body, limits.MAX_TICKETS_PER_SESSION
        )
    except ForeignKeyViolation as exc:
        raise ApiError(422, "unknown_customer", "This customer does not exist.") from exc
    except TicketLimitReached as exc:
        raise ApiError(409, "ticket_limit", "This session has reached its ticket limit.") from exc
    return TicketOut(**await repo.get_ticket(session, ticket_id))


@router.get("/tickets")
async def list_tickets(db: Db, session: Session) -> list[TicketOut]:
    return [TicketOut(**ticket) for ticket in await Repository(db).list_tickets(session)]


@router.post("/tickets/{ticket_id}/run", dependencies=[limited("run")])
async def run(request: Request, ticket_id: UUID, db: Db, session: Session) -> StreamingResponse:
    """Start or continue the ticket's run. Server-sent events, one per saved step."""
    repo = Repository(db)
    ticket = await repo.get_ticket(session, ticket_id)
    if ticket is None:
        raise ApiError(404, "not_found", "Ticket not found.")
    await _count_shared(request, "run")
    claimed = await repo.claim_run(session, ticket_id, limits.LEASE_SECONDS)
    if claimed is None:
        raise _cannot_run((await repo.get_ticket(session, ticket_id))["run_state"])
    return _stream(request, db, session, claimed)


@router.post("/approvals/{approval_id}", dependencies=[limited("approval")])
async def decide(
    request: Request, approval_id: UUID, body: DecisionIn, db: Db, session: Session
) -> StreamingResponse:
    """Save the decision, then continue the run from its checkpoint.

    The two are separate on purpose. If this request dies in between, sending it again finds the
    saved decision, ignores the new one and continues the run.
    """
    repo = Repository(db)
    approval, _ = await repo.decide(session, approval_id, body.decision, body.note or None)
    if approval is None:
        raise ApiError(404, "not_found", "Approval not found.")
    claimed = await repo.claim_run(session, approval["ticket_id"], limits.LEASE_SECONDS)
    if claimed is None:
        raise ApiError(409, "already_decided", f"This was already {approval['decision']}.")
    return _stream(request, db, session, claimed)


@router.get("/runs/{run_id}/trace")
async def get_trace(run_id: UUID, db: Db, session: Session) -> TraceOut:
    trace = await Repository(db).get_trace(session, run_id)
    if trace is None:
        raise ApiError(404, "not_found", "Run not found.")
    calls = [event["payload"] for event in trace["events"] if event["type"] == "model_call"]
    costs = [call["cost_usd"] for call in calls]
    totals = Totals(
        model_calls=len(calls),
        tokens_in=sum(call["tokens_in"] for call in calls),
        tokens_out=sum(call["tokens_out"] for call in calls),
        cost_usd=None if None in costs else sum(costs),
        model_ms=sum(call["latency_ms"] for call in calls),
    )
    return TraceOut(**trace, totals=totals)


def cron_only(request: Request, authorization: Annotated[str, Header()] = "") -> None:
    secret = request.app.state.settings.cron_secret.get_secret_value()
    # With no secret configured, nobody can run it.
    if not secret or not secrets.compare_digest(
        authorization.encode(), f"Bearer {secret}".encode()
    ):
        raise ApiError(401, "unauthorized", "Not allowed.")


@router.get("/cron/daily", dependencies=[Depends(cron_only)])
async def daily_cleanup(db: Db) -> CleanupOut:
    """Run once a day by Vercel. Its database query also keeps the free project awake."""
    deleted = await Repository(db).delete_expired_sessions(limits.CLEANUP_BATCH)
    return CleanupOut(deleted_sessions=deleted)


def _cannot_run(state: str) -> ApiError:
    code, message = {
        "running": ("already_running", "This ticket is being worked on right now."),
        "waiting": ("waiting_for_approval", "This ticket is waiting for a decision."),
        "done": ("already_done", "This ticket is finished."),
    }.get(state, ("try_again", "Please try again."))
    return ApiError(409, code, message)


def _stream(request: Request, db: Database, session: str, claimed: Run) -> StreamingResponse:
    state = request.app.state
    events = run_ticket(
        db,
        state.model,
        state.settings.generation_model,
        session,
        claimed,
        request.state.request_id,
    )
    return StreamingResponse(
        _to_sse(events),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def _to_sse(events: AsyncIterator[dict]) -> AsyncIterator[str]:
    async for event in events:
        # JSON escapes newlines, so the data always fits on one line.
        yield f"event: {event['type']}\ndata: {EventOut(**event).model_dump_json()}\n\n"
