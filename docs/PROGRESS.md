# Progress

Last updated: 2026-12-28

## Done

- Repository, CI workflow and root README
- DocuMind (branch `feat/documind`):
  - API: upload, resumable ingestion, hybrid retrieval, streamed cited answers, rate limits, daily cleanup
  - Web app: upload, progress, streamed answer with sources
  - Supabase: migration `001_init` applied and the `documind-uploads` bucket created
  - Checked locally from WSL: upload, ingestion, a cited answer and a "Not found" answer
  - Vercel projects `documind-api` (Paris, `cdg1`, next to the database) and `documind-web` deployed
  - Checked on the live site: upload, ingestion, a cited answer and a "Not found" answer
  - Custom domain connected: DocuMind and the portfolio open over HTTPS
  - "Try demo" works: three invented documents in `apps/documind/api/demo/` and five sample questions, one of them with no answer. Each was asked once on the live site and gave the expected result; this is a check, not an eval
  - Fixed: answers withdrawn because the model cited a section number instead of the passage id. Same question and passage, real model: wrong 3 of 3 before, right 3 of 3 after

## Next step

DocuMind: the eval set and evals page (needs approval).

Also open:

- Set the daily caps from the real Gemini free-tier limits
- Tune `MIN_SIMILARITY` on development questions (it is 0, so that check is off)
- README and `INTERVIEW.md`
- Reuse database connections within a request

## Run DocuMind locally

In WSL: `.venv` and `node_modules` are Linux installs.

```
cd apps/documind/api && uv run --env-file ../../../.env python scripts/dev.py
cd apps/documind/web && npm run dev
```

Then open http://localhost:3000.

After changing a file in `apps/documind/api/demo/`, load the set again (without `--apply` it only lists the files). This writes to the live database:

```
cd apps/documind/api && uv run --env-file ../../../.env python scripts/seed_demo.py --apply
```

## Live URLs

DocuMind:

- Web: https://documind.swetayadav.online (also https://documind-web-sigma.vercel.app)
- API: https://documind-api-zeta.vercel.app

Custom domain `swetayadav.online` (DNS at Hostinger, records point to Vercel):

- `documind.swetayadav.online`: project `documind-web`. The API's `WEB_ORIGIN` lists both web URLs.
- `swetayadav.online`: project `swetayadav` (portfolio), code in `swetamwene/pichwai-portfolio`; `www` redirects to it.

## Conventions CI expects

- Python API: `requirements.txt` plus `requirements-dev.txt` (including `ruff` and `pytest`)
- Web or Node API: `package.json` with a committed lockfile and `lint` and `test` scripts
