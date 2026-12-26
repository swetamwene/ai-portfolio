---
name: evalforge
description: Build or change the EvalForge prompt and model regression-testing app in apps/evalforge.
---
# EvalForge: prompt regression testing

Version prompts, run them against datasets, score them, and fail CI when quality drops.

Follow CLAUDE.md. Code lives in `apps/evalforge/`. DB schema: `evalforge`.

## Stack
FastAPI, Supabase Postgres, job table (or Vercel Queues), Gemini, Next.js.

## Build order
1. Datasets and immutable prompt versions.
2. Runs processed in small resumable batches.
3. Scorers: exact, regex, JSON schema, semantic similarity, LLM judge with rubric.
4. Compare two runs: score, latency, cost, per-case diffs.
5. CLI script and GitHub Action that gate on a threshold.

## Data model
- datasets, cases(input, expected)
- prompt_versions(id, name, version, template)
- runs(id, prompt_version_id, dataset_id, model, state)
- results(run_id, case_id, output, scores, latency_ms, cost) unique(run_id, case_id)

## API
- POST /v1/datasets
- POST /v1/prompts
- POST /v1/runs
- POST /v1/runs/{id}/step
- GET /v1/runs/{a}/compare/{b}

## Animated frontend
- Cases flip to pass/fail as they finish.
- Animated score bars and a side-by-side diff.

## Deployment notes
- Respect provider rate limits with backoff; batches must be safe to repeat.

## Tests and evals (required to call it done)
- Unit tests for every scorer.
- Hand-label 20 cases and report how often the LLM judge agrees.

## Interview talking points
- Why LLM output is hard to test
- Judge bias
- Idempotent jobs
- CI gating
