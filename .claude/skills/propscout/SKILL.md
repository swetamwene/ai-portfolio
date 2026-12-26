---
name: propscout
description: Build or change the PropScout scraping pipeline and natural-language property search in apps/propscout.
---
# PropScout: property data pipeline and search

Collect listings, clean and deduplicate them, and search them in plain English.

Follow CLAUDE.md. Code lives in `apps/propscout/`. DB schema: `propscout`.

## Stack
FastAPI, httpx + selectolax, Supabase Postgres + pgvector, Gemini, Next.js, MapLibre.

## Build order
1. Build a small demo listings site with invented data, paginated with messy formats, inside this app.
2. Crawler with robots.txt check, rate limit, retries and resumable frontier.
3. Normalise price, area and location; deduplicate with content hashes.
4. LLM turns a query into validated filters, plus semantic ranking.
5. Daily cron refresh and a data-quality report.

## Data model
- crawl_runs, frontier(url unique, state)
- raw_pages(url, hash, fetched_at)
- listings(id, source_url, price, area, lat, lng, embedding)
- quality_issues

## API
- POST /v1/crawl/step (protected by CRON_SECRET)
- GET /v1/search?q=
- GET /v1/listings/{id}
- GET /v1/quality

## Animated frontend
- Pipeline stages fill as records move through.
- Map pins drop in and reorder with results.

## Deployment notes
- No headless browser in functions. Do not scrape third-party sites whose terms forbid it.

## Tests and evals (required to call it done)
- Fixture-based parser tests.
- 25 queries with expected filters; report accuracy.
- Re-running a crawl creates no duplicates.

## Interview talking points
- Idempotent pipelines
- Scraping ethics
- Deduplication
- LLM to structured filters
