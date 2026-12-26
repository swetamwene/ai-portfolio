---
name: askdb
description: Build or change the AskDB natural-language-to-SQL app with read-only guardrails in apps/askdb.
---
# AskDB: plain English to safe SQL

Ask questions about a sample sales database and get checked SQL, results and a chart.

Follow CLAUDE.md. Code lives in `apps/askdb/`. DB schema: `askdb`.

## Stack
FastAPI, Supabase Postgres, sqlglot, Gemini, Next.js.

## Build order
1. Synthetic sales data in its own schema.
2. A database role with SELECT only on that schema, statement timeout and row limit.
3. Schema-aware generation.
4. Parse SQL and allow a single SELECT on allowed tables and functions.
5. EXPLAIN cost limit, one repair attempt, then run.
6. Query history and chart choice.

## Data model
- sales_demo tables (customers, products, orders, items)
- query_log(question, sql, status, rows, ms)

## API
- POST /v1/ask
- GET /v1/schema
- GET /v1/history

## Animated frontend
- Question becomes SQL with staged checks lighting up.
- Query plan as an animated tree, rows and chart transitioning in.

## Deployment notes
- Use a separate connection string for the read-only role. Never use the service role to run generated SQL.

## Tests and evals (required to call it done)
- 30 questions scored by result equality.
- Attack suite: writes, multiple statements, system catalogs, other schemas, slow queries. All must be blocked.

## Interview talking points
- Defence in depth
- Why prompts are not a security boundary
- Query plans
- Evaluating SQL by results
