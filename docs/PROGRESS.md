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

## Next step

DocuMind, each needing approval: demo documents ("Try demo" is disabled until they exist), then the eval set and evals page.

Also open:

- Correct answers are sometimes withdrawn: for a two-part question over one passage with several headings, the model cited `[5]` and `[4]` (section positions) instead of passage `[1]`, 3 times out of 3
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

## Live URLs

DocuMind:

- Web: https://documind.swetayadav.online (also https://documind-web-sigma.vercel.app)
- API: https://documind-api-zeta.vercel.app

Custom domain `swetayadav.online` (DNS at Hostinger, records point to Vercel):

- `documind.swetayadav.online`: project `documind-web`. The API's `WEB_ORIGIN` lists both web URLs.
- `swetayadav.online`: project `swetayadav` (portfolio); `www` redirects to it.

## Conventions CI expects

- Python API: `requirements.txt` plus `requirements-dev.txt` (including `ruff` and `pytest`)
- Web or Node API: `package.json` with a committed lockfile and `lint` and `test` scripts
