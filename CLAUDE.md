# Common rules (apply to every project)

## Owner
Sweta, an AI/ML and full-stack developer (Python, JavaScript, Node, React/Next.js, MongoDB, MySQL). She must be able to explain every design choice in an interview, so prefer clear code over clever code and explain decisions as you go.

## Repo layout (single root repo)
```
ai-portfolio/
  apps/<slug>/web/    Next.js + TypeScript + Tailwind
  apps/<slug>/api/    FastAPI (Python), or Node where the skill says so
  docs/PROGRESS.md    status, live URLs, next step
  .github/workflows/  CI
  README.md           index of all projects with live links
```
- Each app is self-contained: no shared workspace packages, so each folder deploys alone.
- Each `web` and `api` folder is its own Vercel project, named `<slug>-web` and `<slug>-api`.

## Vercel facts to design around (verify with `vercel docs search` before relying on them)
- Hobby plan: non-commercial use, 300s max function duration, 4.5 MB request body.
- Legacy cron jobs run at most once per day on Hobby.
- No always-on workers, Celery, MQTT broker or local model hosting. Use chunked jobs stored in Postgres, Vercel Queues/Workflows where suitable, and SSE or Supabase Realtime for live updates.
- Large files upload directly from the browser to storage, never through a function.
- No custom domain. Use the `*.vercel.app` URLs.

## Data and services (free tiers)
- ONE Supabase project for everything (the free plan allows only 2 active). One Postgres schema per app, named after the slug with underscores. Always write schema-qualified table names.
- From serverless functions use the Supabase transaction pooler, with prepared statements disabled.
- Enable row level security on any table reachable through the Supabase client keys.
- Redis: Upstash (through the Vercel Marketplace). Prefix every key with the slug.
- LLM: Gemini API by default, behind a small provider interface so it can be swapped. Check current model names and free limits in the official docs; never hardcode from memory.
- Free Supabase projects pause after a week of inactivity: add one daily cron that runs a trivial query.
- If anything would cost money or need a card, stop and ask.

## Security
- Never commit secrets. Keep `.env*` ignored (except `.env.example`). Set secrets with `vercel env add`; Sweta types the values herself.
- Never put secret keys in `NEXT_PUBLIC_*` variables.
- Every public endpoint that calls an LLM needs per-IP rate limiting, an input size cap and a global daily cap.
- CORS: allow only the matching web URL and localhost.
- Use synthetic or openly licensed data only. No personal data, and no code or data from any past employer or internship.

## Backend standard
- Typed request/response schemas, versioned routes (`/v1`), consistent error shape, `/health`.
- SQL migrations checked in; indexes justified in comments.
- Structured logs with request id, latency, token use and estimated cost.
- Tests: unit and API tests (pytest or vitest) with the LLM mocked, plus a small real eval set run manually.

## Frontend standard
- Use the frontend-design skill if available. Each app gets its own look.
- Animation with Motion (Framer Motion); React Flow for graphs; GSAP or Three.js only when they earn their weight.
- Animations must show what the system is really doing (real events and states), not decoration.
- Respect `prefers-reduced-motion`; work on mobile; include loading, empty and error states.
- A "Try demo" button with seeded data so a recruiter needs no signup.

## Honesty
- READMEs report only measured numbers, with how they were measured. Never invent metrics, users or impact.
- Label simulated data and mocked parts clearly.

## Definition of done (per project)
1. Tests and lint pass; `next build` passes.
2. Deployed; live URL opened and the main flow checked in a browser.
3. README: problem, architecture diagram (Mermaid), setup, API, eval results, trade-offs, limits.
4. `INTERVIEW.md`: 10 likely questions with answers grounded in the code.
5. `docs/PROGRESS.md` and root README updated; committed and pushed.

## Git
Small commits with clear messages (`feat(documind): hybrid search`). Commit as Sweta. Never force-push.
