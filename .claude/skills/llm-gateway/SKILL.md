---
name: llm-gateway
description: Build or change the LLM Gateway service (routing, caching, rate limits, cost tracking) in apps/llm-gateway.
---
# LLM Gateway

One API in front of several models, with keys, limits, caching, fallback and a cost dashboard.

Follow CLAUDE.md. Code lives in `apps/llm-gateway/`. DB schema: `llm_gateway`.

## Stack
Node + TypeScript (Hono), Upstash Redis, Supabase Postgres, Next.js.

## Build order
1. OpenAI-style chat endpoint with streaming.
2. Gateway API keys stored hashed, with per-key limits and budgets.
3. Atomic token-bucket rate limiting in Redis.
4. Exact-match cache per key; optional semantic cache with a strict threshold.
5. Routing rules, timeout, retry with backoff, fallback, circuit breaker.
6. Two real providers if free tiers allow, plus a labelled mock provider for failure demos.

## Data model
- api_keys(id, hash, rpm, daily_budget)
- requests(id, key_id, model, tokens_in, tokens_out, cost, latency_ms, cache_hit, status)

## API
- POST /v1/chat/completions
- POST /v1/keys (admin)
- GET /v1/usage

## Animated frontend
- Requests travel as particles: limiter, cache, router, provider.
- "Break provider" toggle shows fallback live.

## Deployment notes
- Public demo uses a heavily limited demo key created server-side.

## Tests and evals (required to call it done)
- Concurrency test showing the limit holds.
- Fallback and cache-isolation tests.
- Load test with the mock provider; report p50/p95 and how measured.

## Interview talking points
- Token bucket vs sliding window
- Cache correctness risks
- Circuit breakers
- Cost accounting
