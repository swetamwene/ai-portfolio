"""Request and response shapes."""

from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, StringConstraints

from app import limits

Subject = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=limits.MAX_SUBJECT_CHARS)
]
Body = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=limits.MAX_BODY_CHARS)
]
Note = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=limits.MAX_NOTE_CHARS)
]


class Health(BaseModel):
    status: str


class SessionOut(BaseModel):
    token: str
    expires_at: datetime


class OrderOut(BaseModel):
    id: str
    item: str
    total_cents: int
    status: str
    ordered_days_ago: int
    delivered_days_ago: int | None
    final_sale: bool
    refunded_cents: int


class CustomerOut(BaseModel):
    id: str
    name: str
    orders: list[OrderOut]


class SampleOut(BaseModel):
    id: str
    customer_id: str
    label: str
    subject: str
    body: str


class ShopOut(BaseModel):
    customers: list[CustomerOut]
    samples: list[SampleOut]


class TicketIn(BaseModel):
    customer_id: Annotated[str, StringConstraints(max_length=20)]
    subject: Subject
    body: Body


class TicketOut(BaseModel):
    id: UUID
    customer_id: str
    customer_name: str
    subject: str
    body: str
    status: str
    created_at: datetime
    run_id: UUID
    run_state: str
    outcome: str | None
    reply: str | None


class DecisionIn(BaseModel):
    decision: Literal["approved", "rejected"]
    note: Note | None = None


class EventOut(BaseModel):
    seq: int
    node: str | None
    type: str
    payload: dict[str, Any]
    created_at: datetime | None = None


class ApprovalOut(BaseModel):
    id: UUID
    action: dict[str, Any]
    decision: str | None
    note: str | None


class Totals(BaseModel):
    model_calls: int
    tokens_in: int
    tokens_out: int
    cost_usd: float | None  # None if the model's price is not known
    model_ms: int


class TraceOut(BaseModel):
    ticket: TicketOut
    events: list[EventOut]
    approval: ApprovalOut | None
    totals: Totals


class CleanupOut(BaseModel):
    deleted_sessions: int
