# Progress

Last updated: 2026-12-26

## Done

- Git repository and public GitHub repo `ai-portfolio`
- `.gitignore` covering env files, keys, dependencies and build output
- CI workflow (no apps yet, so only the env-file check and app detection run)
- Root README

## Next step

Project 1, DocuMind. **Blocked until** the Supabase project and environment configuration are ready.

- [ ] Supabase project created (one project shared by all apps)
- [ ] `DATABASE_URL` (transaction pooler), `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`
- [ ] `GEMINI_API_KEY`
- [ ] `UPSTASH_REDIS_REST_URL`, `UPSTASH_REDIS_REST_TOKEN`

Values go in an untracked `.env` file or `vercel env add`, never in chat or in git.

## Live URLs

None yet.

## Conventions CI expects

- Python API: `requirements.txt` plus `requirements-dev.txt` (including `ruff` and `pytest`)
- Web or Node API: `package.json` with a committed lockfile and `lint` and `test` scripts
