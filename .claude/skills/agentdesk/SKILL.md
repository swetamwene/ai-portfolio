---
name: agentdesk
description: Build or change the AgentDesk LangGraph support-agent app with tool calls and human approval in apps/agentdesk.
---
# AgentDesk: support agents with human approval

A support desk for a fictional shop: agents triage tickets, call tools, and pause for approval before risky actions.

Follow CLAUDE.md. Code lives in `apps/agentdesk/`. DB schema: `agentdesk`.

## Stack
FastAPI, LangGraph with a Postgres checkpointer, Supabase, Gemini, Next.js, React Flow.

## Build order
1. Seed customers, orders and policy articles (all synthetic).
2. Graph: triage, retrieve, act, review.
3. Typed tools: get_order, search_policy, draft_reply, issue_refund (simulated).
4. Interrupt before refund; resume on approve/reject, surviving a cold start.
5. Idempotency keys so a retry never refunds twice.
6. Full trace view with cost per ticket.

## Data model
- tickets(id, customer_id, status)
- runs(id, ticket_id, state, thread_id)
- events(id, run_id, seq, node, type, payload)
- approvals(id, run_id, action, decision)
- refunds(id, order_id, idempotency_key unique)

## API
- POST /v1/tickets
- POST /v1/tickets/{id}/run (SSE events)
- POST /v1/approvals/{id}
- GET /v1/runs/{id}/trace

## Animated frontend
- Live graph: active node pulses, edges animate from real events.
- Approval card slides in while the graph visibly pauses.

## Deployment notes
- State lives in Postgres, never in function memory.
- Cap steps per run to stop loops.

## Tests and evals (required to call it done)
- 20 scripted tickets with expected tool calls and outcomes.
- Tests: no refund without approval; duplicate approval does nothing; injection text in a ticket cannot call tools directly.

## Interview talking points
- Why a graph rather than one prompt
- Checkpointing
- Idempotency
- Limiting agent permissions
