"""Every query the app makes. Anything that belongs to a visitor is filtered by their session."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from psycopg import AsyncCursor
from psycopg.types.json import Jsonb

from app.db import Database


class LeaseLost(Exception):
    """Another request has taken over this run, so this one must not write any more."""


class TicketLimitReached(Exception):
    pass


@dataclass(frozen=True)
class Order:
    id: str
    item: str
    total_cents: int
    status: str
    ordered_days_ago: int
    delivered_days_ago: int | None
    final_sale: bool
    refunded_cents: int  # by this visitor only: each visitor has their own copy of the shop


@dataclass(frozen=True)
class Run:
    """A run this request holds the lease of."""

    id: UUID
    thread_id: str
    lease: UUID
    customer_id: str
    subject: str
    body: str


# Refunds have no session column: they belong to one through approval, run and ticket.
SELECT_ORDERS = """
select o.id, o.item, o.total_cents, o.status, o.ordered_days_ago, o.delivered_days_ago,
       o.final_sale,
       (select coalesce(sum(f.amount_cents), 0)::int
        from agentdesk.refunds f
        join agentdesk.approvals a on a.id = f.idempotency_key
        join agentdesk.runs r on r.id = a.run_id
        join agentdesk.tickets t on t.id = r.ticket_id
        where f.order_id = o.id and t.session_hash = %(session)s) as refunded_cents
from agentdesk.orders o
where o.customer_id = %(customer)s
"""

# plainto_tsquery requires every word, which often matches nothing for a whole question.
# Turning its "&" into "|" matches any word and lets the rank sort them.
SEARCH_POLICY = """
select p.title, p.body
from agentdesk.policy_articles p
cross join (
    select replace(plainto_tsquery('english', %(query)s)::text, ' & ', ' | ')::tsquery
) as q (query)
where p.tsv @@ q.query
order by ts_rank_cd(p.tsv, q.query) desc, p.id
limit %(limit)s
"""

LIST_TICKETS = """
select t.id, t.customer_id, c.name as customer_name, t.subject, t.body, t.status, t.created_at,
       r.id as run_id, r.state as run_state, r.outcome, r.reply
from agentdesk.tickets t
join agentdesk.customers c on c.id = t.customer_id
left join agentdesk.runs r on r.ticket_id = t.id
where t.session_hash = %(session)s
"""

# The one place a run changes hands. It can be claimed when it is stopped, when its decision has
# been made, or when the request that was working on it died and its lease ran out.
CLAIM_RUN = """
update agentdesk.runs r
set state = 'running', lease_token = gen_random_uuid(),
    lease_until = now() + make_interval(secs => %(seconds)s), updated_at = now()
from agentdesk.tickets t
where r.ticket_id = t.id and t.id = %(ticket)s and t.session_hash = %(session)s
  and (r.state = 'stopped'
       or (r.state = 'running' and r.lease_until < now())
       or (r.state = 'waiting' and not exists (
               select 1 from agentdesk.approvals a
               where a.run_id = r.id and a.decision is null)))
returning r.id, r.thread_id, r.lease_token as lease, t.customer_id, t.subject, t.body
"""

# Matching the lease means a late, superseded request can write nothing.
ADD_EVENT = """
insert into agentdesk.events (run_id, seq, node, type, payload)
select r.id,
       (select coalesce(max(e.seq), 0) + 1 from agentdesk.events e where e.run_id = r.id),
       %(node)s, %(type)s, %(payload)s
from agentdesk.runs r
where r.id = %(run)s and r.lease_token = %(lease)s
returning seq, node, type, payload, created_at
"""

RELEASE_RUN = """
update agentdesk.runs
set state = %(state)s, outcome = %(outcome)s, reply = %(reply)s,
    lease_token = null, lease_until = null, updated_at = now()
where id = %(run)s and lease_token = %(lease)s
"""

# "decision is null" makes the first decision final. A second one changes nothing.
DECIDE = """
update agentdesk.approvals a
set decision = %(decision)s, note = %(note)s, decided_at = now()
from agentdesk.runs r
join agentdesk.tickets t on t.id = r.ticket_id
where a.id = %(id)s and a.run_id = r.id and t.session_hash = %(session)s
  and a.decision is null
"""

GET_APPROVAL = """
select a.id, a.decision, a.note, r.ticket_id
from agentdesk.approvals a
join agentdesk.runs r on r.id = a.run_id
join agentdesk.tickets t on t.id = r.ticket_id
where a.id = %(id)s and t.session_hash = %(session)s
"""


class Repository:
    def __init__(self, db: Database) -> None:
        self._db = db

    # Sessions

    async def create_session(self, session: str, ttl: timedelta) -> datetime:
        row = await self._one(
            """insert into agentdesk.sessions (token_hash, expires_at)
               values (%(session)s, now() + %(ttl)s) returning expires_at""",
            {"session": session, "ttl": ttl},
        )
        return row["expires_at"]

    async def session_is_live(self, session: str) -> bool:
        row = await self._one(
            """select 1 from agentdesk.sessions
               where token_hash = %(session)s and expires_at > now()""",
            {"session": session},
        )
        return row is not None

    async def delete_expired_sessions(self, limit: int) -> int:
        """Delete old sessions and, by cascade, their tickets, runs, events and checkpoints."""
        async with self._db.transaction() as db:
            await db.execute(
                """delete from agentdesk.sessions where token_hash in (
                       select token_hash from agentdesk.sessions
                       where expires_at < now() order by expires_at limit %(limit)s)""",
                {"limit": limit},
            )
            return db.rowcount

    # The shop

    async def list_customers(self) -> list[dict]:
        return await self._all("select id, name from agentdesk.customers order by id", {})

    async def list_orders(self, session: str, customer_id: str) -> list[Order]:
        rows = await self._all(
            SELECT_ORDERS + " order by o.id", {"session": session, "customer": customer_id}
        )
        return [Order(**row) for row in rows]

    async def get_order(self, session: str, customer_id: str, order_id: str) -> Order | None:
        row = await self._one(
            SELECT_ORDERS + " and o.id = %(id)s",
            {"session": session, "customer": customer_id, "id": order_id},
        )
        return Order(**row) if row else None

    async def search_policy(self, query: str, limit: int) -> list[dict]:
        return await self._all(SEARCH_POLICY, {"query": query, "limit": limit})

    # Tickets

    async def create_ticket(
        self, session: str, customer_id: str, subject: str, body: str, limit: int
    ) -> UUID:
        values = {
            "session": session,
            "customer": customer_id,
            "subject": subject,
            "body": body,
        }
        async with self._db.transaction() as db:
            # The row lock stops two parallel requests from both passing the ticket limit.
            await db.execute(
                "select 1 from agentdesk.sessions where token_hash = %(session)s for update",
                values,
            )
            await db.execute(
                "select count(*) as n from agentdesk.tickets where session_hash = %(session)s",
                values,
            )
            if (await db.fetchone())["n"] >= limit:
                raise TicketLimitReached
            await db.execute(
                """with ticket as (
                       insert into agentdesk.tickets (session_hash, customer_id, subject, body)
                       values (%(session)s, %(customer)s, %(subject)s, %(body)s) returning id)
                   insert into agentdesk.runs (ticket_id, thread_id)
                   select id, 'ticket-' || id from ticket returning ticket_id""",
                values,
            )
            return (await db.fetchone())["ticket_id"]

    async def list_tickets(self, session: str) -> list[dict]:
        return await self._all(LIST_TICKETS + " order by t.created_at desc", {"session": session})

    async def get_ticket(self, session: str, ticket_id: UUID) -> dict | None:
        return await self._one(
            LIST_TICKETS + " and t.id = %(id)s", {"session": session, "id": ticket_id}
        )

    # Runs

    async def claim_run(self, session: str, ticket_id: UUID, seconds: int) -> Run | None:
        """Lease the ticket's run, or None if it is busy, waiting for a person, or done."""
        row = await self._one(
            CLAIM_RUN, {"session": session, "ticket": ticket_id, "seconds": seconds}
        )
        return Run(**row) if row else None

    async def add_event(self, run: Run, type: str, node: str | None, payload: dict) -> dict:
        async with self._db.transaction() as db:
            return await self._add_event(db, run, type, node, payload)

    async def pause_run(self, run: Run, action: dict) -> dict:
        """Ask a person. The approval, its event and the new state are saved together."""
        async with self._db.transaction() as db:
            await db.execute(
                """insert into agentdesk.approvals (id, run_id, action)
                   values (%(id)s, %(run)s, %(action)s) on conflict (id) do nothing""",
                {"id": action["approval_id"], "run": run.id, "action": Jsonb(action)},
            )
            event = await self._add_event(db, run, "approval_requested", "approval", action)
            await self._release(db, run, "waiting", "waiting")
            return event

    async def finish_run(self, run: Run, outcome: str, reply: str | None) -> dict:
        async with self._db.transaction() as db:
            payload = {"outcome": outcome, "reply": reply}
            event = await self._add_event(db, run, "run_finished", None, payload)
            status = "escalated" if outcome == "escalated" else "resolved"
            await self._release(db, run, "done", status, outcome, reply)
            return event

    async def stop_run(self, run: Run, code: str, message: str) -> dict:
        """The run did not finish. It can be claimed again and continues from its checkpoint."""
        async with self._db.transaction() as db:
            payload = {"code": code, "message": message}
            event = await self._add_event(db, run, "run_stopped", None, payload)
            await self._release(db, run, "stopped", "open")
            return event

    async def get_trace(self, session: str, run_id: UUID) -> dict | None:
        ticket = await self._one(
            LIST_TICKETS + " and r.id = %(run)s", {"session": session, "run": run_id}
        )
        if ticket is None:
            return None
        events = await self._all(
            """select seq, node, type, payload, created_at from agentdesk.events
               where run_id = %(run)s order by seq""",
            {"run": run_id},
        )
        approval = await self._one(
            """select id, action, decision, note from agentdesk.approvals
               where run_id = %(run)s order by created_at desc limit 1""",
            {"run": run_id},
        )
        return {"ticket": ticket, "events": events, "approval": approval}

    # Approvals and refunds

    async def decide(
        self, session: str, approval_id: UUID, decision: str, note: str | None
    ) -> tuple[dict | None, bool]:
        """The approval as it now stands, and whether this call was the one that decided it."""
        values = {"session": session, "id": approval_id, "decision": decision, "note": note}
        async with self._db.transaction() as db:
            await db.execute(DECIDE, values)
            decided_now = db.rowcount == 1
            await db.execute(GET_APPROVAL, values)
            return await db.fetchone(), decided_now

    async def get_decision(self, run: Run, approval_id: str) -> dict | None:
        """What the person decided. The graph resumes with this, never with request data."""
        return await self._one(
            """select decision, note from agentdesk.approvals
               where id = %(id)s and run_id = %(run)s and decision is not null""",
            {"id": approval_id, "run": run.id},
        )

    async def issue_refund(self, approval_id: str) -> str:
        """Simulated: writes a row, moves no money.

        Order and amount come from the approval row, so what is paid is what the person saw.
        Returns issued, already_issued, not_approved or over_order_total.
        """
        async with self._db.transaction() as db:
            await db.execute(
                """select a.action ->> 'order_id' as order_id,
                          (a.action ->> 'amount_cents')::int as amount_cents,
                          t.session_hash as session, t.customer_id as customer
                   from agentdesk.approvals a
                   join agentdesk.runs r on r.id = a.run_id
                   join agentdesk.tickets t on t.id = r.ticket_id
                   where a.id = %(id)s and a.decision = 'approved'""",
                {"id": approval_id},
            )
            approved = await db.fetchone()
            if approved is None:
                return "not_approved"
            # One refund at a time per visitor, so two tickets about the same order cannot
            # both pass the check on what is left to refund.
            await db.execute(
                "select 1 from agentdesk.sessions where token_hash = %(session)s for update",
                approved,
            )
            await db.execute(
                "select 1 from agentdesk.refunds where idempotency_key = %(id)s",
                {"id": approval_id},
            )
            if await db.fetchone():
                return "already_issued"
            await db.execute(SELECT_ORDERS + " and o.id = %(order_id)s", approved)
            order = Order(**await db.fetchone())
            if approved["amount_cents"] > order.total_cents - order.refunded_cents:
                return "over_order_total"
            await db.execute(
                """insert into agentdesk.refunds (order_id, idempotency_key, amount_cents)
                   values (%(order_id)s, %(id)s, %(amount_cents)s)""",
                {**approved, "id": approval_id},
            )
            return "issued"

    # Helpers

    async def _one(self, sql: str, values: dict) -> dict | None:
        async with self._db.transaction() as db:
            await db.execute(sql, values)
            return await db.fetchone()

    async def _all(self, sql: str, values: dict) -> list[dict]:
        async with self._db.transaction() as db:
            await db.execute(sql, values)
            return await db.fetchall()

    async def _add_event(
        self, db: AsyncCursor, run: Run, type: str, node: str | None, payload: dict
    ) -> dict:
        values = {"run": run.id, "lease": run.lease, "type": type, "node": node}
        await db.execute(ADD_EVENT, {**values, "payload": Jsonb(payload)})
        event = await db.fetchone()
        if event is None:
            raise LeaseLost
        return event

    async def _release(
        self,
        db: AsyncCursor,
        run: Run,
        state: str,
        ticket_status: str,
        outcome: str | None = None,
        reply: str | None = None,
    ) -> None:
        values = {"run": run.id, "lease": run.lease, "state": state}
        await db.execute(RELEASE_RUN, {**values, "outcome": outcome, "reply": reply})
        await db.execute(
            """update agentdesk.tickets set status = %(status)s
               where id = (select ticket_id from agentdesk.runs where id = %(run)s)""",
            {"status": ticket_status, "run": run.id},
        )
