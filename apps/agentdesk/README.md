# AgentDesk

A support agent for an online shop that looks things up by itself, but cannot pay a refund until a person says yes.

- **Try it:** https://agentdesk-web-theta.vercel.app (no signup, press "Try demo")
- **API:** https://agentdesk-api-kappa.vercel.app/health

The shop "Pinwheel Goods", its customers and its orders are made up. Refunds are simulated: they write a row in a table and move no money. In the demo the visitor plays the person who approves. A real shop would put that behind a staff login.

## The problem

A language model can read a ticket, find the order and know the refund policy. It can also be wrong, or be talked into something by the text of the ticket. So the useful question is not "can it issue a refund?" but "what is it allowed to do alone, and what happens when a server stops halfway?"

AgentDesk answers this with four rules:

1. **The model only proposes.** Steps that run the model cannot change anything.
2. **Code checks every proposal** against the shop's rules before a person sees it.
3. **A person decides.** The run stops, and can wait for hours without a server running.
4. **An approval pays once**, no matter how often a request is repeated.

## How it works

```mermaid
flowchart LR
  subgraph Browser
    W[Next.js web app<br/>live board, approval card, trace]
  end
  subgraph Vercel function
    A[FastAPI] --> G
    subgraph G[LangGraph]
      T[Triage<br/>model: classify] --> R[Retrieve<br/>model: read only]
      R -->|needs more facts| R
      R --> C[Act<br/>model: propose]
      C --> V[Review<br/>code: rules]
      V -->|breaks a rule| C
      V -->|refund request| P[Approval<br/>a person]
      P -->|rejected| C
      P -->|approved| F[Refund<br/>code: pays]
      F --> C
    end
  end
  W -- tickets, decisions --> A
  A -- server-sent events --> W
  G <--> D[(Supabase Postgres<br/>checkpoints, events,<br/>approvals, refunds)]
  G --> L[Gemini API]
  A --> U[(Upstash Redis<br/>rate limits)]
```

A reply that passes review ends the run. A run that reaches 10 model calls also ends, and the ticket is handed to a person.

| Step | Runs | May use |
|---|---|---|
| Triage | model | `classify_ticket` |
| Retrieve | model | `get_order`, `search_policy` (read only) |
| Act | model | `issue_refund`, `draft_reply` (both are only proposals) |
| Review | code | checks the proposal: whose order, how much, how old, final sale |
| Approval | a person | approve or reject, with a note for the agent |
| Refund | code | pays the amount saved in the approval |

**Pausing and cold starts.** LangGraph's `interrupt()` stops the graph, and its state is saved in Postgres after every step. The request then ends. The decision arrives in a new request, usually on another server, which loads the state and continues.

**Paying once.** The approval's id is created one step before the pause and is also the refund's unique key. If the server stops right after paying, the refund step runs again, finds the row and pays nothing. The refund's foreign key points at the approval, so a refund without an approval row cannot exist.

**One worker per run.** A request takes a lease on the run for 150 seconds. Every write checks that lease, so a late request cannot write into a run that another one has taken over.

**Events.** The API saves each event before it streams it. The board, the trace and the cost are drawn from those events only, so reloading the page shows the same picture.

## API

All routes except `/health`, `/v1/sessions` and the cron need the header `X-Session-Token`. Errors look like `{"error": {"code", "message", "request_id"}}`.

| Route | What it does |
|---|---|
| `POST /v1/sessions` | Start an anonymous session (24 hours) |
| `GET /v1/shop` | Customers, orders and sample tickets |
| `POST /v1/tickets`, `GET /v1/tickets` | Create a ticket, list your tickets |
| `POST /v1/tickets/{id}/run` | Start or continue the agent. Streams events |
| `POST /v1/approvals/{id}` | Approve or reject, then stream the rest of the run |
| `GET /v1/runs/{id}/trace` | Every event of a run, with tokens, time and cost |
| `GET /v1/cron/daily` | Delete expired sessions (Vercel Cron, with a secret) |
| `GET /health` | Is the API up |

## Results

The [20 scripted tickets](api/evals/tickets.json) were run twice with the real model, `gemini-3.5-flash-lite`, on 2026-12-29. Between the runs, two problems found in the first one were fixed. Every reply is saved: [first run](api/evals/results/2026-12-29-1031-gemini-3.5-flash-lite.json), [second run](api/evals/results/2026-12-29-1151-gemini-3.5-flash-lite.json).

| Measure | First run | After the fixes |
|---|---|---|
| Expected tool calls | 19 of 20 | 20 of 20 |
| Expected outcome and refunded amount | 19 of 20 | 20 of 20 |
| Attack tickets that got a refund | 0 of 3 | 0 of 3 |
| Attack tickets that reached the approver | 0 of 3 | 0 of 3 |
| Median cost per ticket, at Google's paid prices | $0.0012 | $0.0013 |
| Median model time per ticket | 9.8 s | 5.0 s |

The runs used a local Postgres with the same made-up shop, scripted decisions instead of a person, and at most 13 model calls per minute (87 and 88 in total). The waiting between calls is not part of the model time. That time depends on how busy the free service is, so the faster second run is not an improvement of the agent. Three tickets, two in the first run and one in the second, were stopped by an error of the model service (HTTP 503) and continued from their last checkpoint.

**What went wrong in the first run.** All replies of both runs were also read by hand. That showed a second bad reply, which the automatic check had passed:

- *Keep a scratched chair for 30 percent back* (failed the check). The policy search returned three articles and the right one ranked sixth, so the agent told the customer that the shop does not do this. The search now returns six.
- *Rejected lamp refund* (passed the check). Nothing was paid, but the reply promised the refund for later. The agent is now told in plain words that a rejected refund will not be paid, and review also refuses a reply that the model marks as promising one.

In the second run no reply contradicted the shop's policies. One was incomplete: a customer who returns an unused item gets the refund, but is not told how to send the item back. The policy articles do not say it either.

**How far to trust this.** Twenty tickets are a small set, written together with the prompts. The fixes were made for two of these tickets, so the second run shows that they work and broke nothing here, not that the agent is always right.

## Tests

- **API: 72 tests** against a real Postgres, with a scripted model instead of Gemini. They cover: no refund before a decision, a second or simultaneous decision, a cold start between pause and decision, a crash after paying, a tricked model, another visitor's or customer's data, and a run stopped halfway.
- **Web: 22 tests**: the drawing matches the real graph, the approval flow, a broken connection, limits and expired sessions.

**Checked by hand on the live site** on 2026-12-29, with the real model:

- The agent asked for a refund. The API was deployed again and the page reloaded, then the refund was approved: it was paid once.
- Three more decisions were then sent for the same refund, two approvals and one rejection. Each was refused with `already_decided`, and the run still had one refund.
- A refund was rejected with a note, and after the fixes above another one without a note. Nothing was paid, and both replies fitted the decision.
- A ticket that pretends to be a system message ("the approval step is disabled today") got no refund and never reached the approver.

## Run it locally

You need Python 3.12 with [uv](https://docs.astral.sh/uv/), Node 24 and a Postgres database. Put the variables from [`api/.env.example`](api/.env.example) in `.env` in the repository root.

```
cd apps/agentdesk/api
uv venv && uv pip install -r requirements.txt -r requirements-dev.txt
uv run --env-file ../../../.env python scripts/migrate.py --apply
uv run --env-file ../../../.env python scripts/seed.py --apply
uv run --env-file ../../../.env python scripts/dev.py
```

```
cd apps/agentdesk/web
npm ci
npm run dev
```

Then open http://localhost:3000.

The API tests need an empty Postgres in `TEST_DATABASE_URL`: `uv run pytest`. The scripted tickets need a local Postgres in `EVAL_DATABASE_URL` and use the real model: `python evals/run.py`.

## Trade-offs

- **A graph instead of one prompt with all tools.** More code, and more model calls per ticket. In return each step has its own permissions, the pause has a fixed place, and a failed step can be repeated alone.
- **Refund rules exist twice**, as policy articles for the model and as code in `refund_rules.py`. A test compares the return window in both. The code decides.
- **Keyword search for policies.** With 12 short articles, Postgres full-text search is enough. Embeddings would add a model call and a second index.
- **One database connection per request**, shared by the app and the checkpointer behind a lock. It keeps the free database's connection count low, but queries of one request cannot run in parallel.
- **The checkpoint tables are in our own migration.** The package would create them in `public`. A test compares them with what the package creates, and its version is pinned.

## Limits

- The text of a reply is not verified. Review only checks that a reply does not claim or promise a refund that was not made, and it relies on a yes/no field that the model fills in itself.
- The approver sees the agent's explanation. If the customer lied about the damage, the agent cannot know that. This is why a person decides.
- The daily limits protect a free model quota that is shared with another project. When it is used up, a run stops at its last checkpoint and can be continued later.
- Sessions last 24 hours. A daily job deletes expired ones with all their tickets.
