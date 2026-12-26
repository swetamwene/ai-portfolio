# Progress

Last updated: 2026-12-26

## Done

- Repository, CI workflow and root README
- DocuMind (branch `feat/documind`, not pushed):
  - API: upload, resumable ingestion, hybrid retrieval, streamed cited answers, rate limits, daily cleanup
  - Web app: upload, progress, streamed answer with sources
  - Supabase: migration `001_init` applied and the `documind-uploads` bucket created

## Next step

DocuMind, each needing approval: demo documents, eval set and evals page, then deployment.

Also open:

- Set the daily caps from the real Gemini free-tier limits
- Tune `MIN_SIMILARITY` on development questions (it is 0, so that check is off)
- README and `INTERVIEW.md`
- Deploy the API in the same region as the database; reuse database connections within a request

## Run DocuMind locally

```
cd apps/documind/api && uv run --env-file ../../../.env python scripts/dev.py
cd apps/documind/web && npm run dev
```

Then open http://localhost:3000.

## Live URLs

None yet.

## Conventions CI expects

- Python API: `requirements.txt` plus `requirements-dev.txt` (including `ruff` and `pytest`)
- Web or Node API: `package.json` with a committed lockfile and `lint` and `test` scripts
