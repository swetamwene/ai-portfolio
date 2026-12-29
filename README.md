# AI portfolio

Ten AI and backend projects in one repository, built to run on free tiers and deploy to Vercel.

**Status:** DocuMind and AgentDesk are deployed. AgentDesk's eval results are in its README; DocuMind's evals are still to come. The other projects have not been started. See [docs/PROGRESS.md](docs/PROGRESS.md).

## Projects

Listed in build order. Each link goes to the build spec, or to the app once it has a README; live links are added as projects are finished.

| # | Project | What it will do | Status | Live |
|---|---------|-----------------|--------|------|
| 1 | [DocuMind](.claude/skills/documind/SKILL.md) | Cited document Q&A with hybrid search and evals | In progress | [Open](https://documind.swetayadav.online) |
| 2 | [AgentDesk](apps/agentdesk/README.md) | Support agents that pause for human approval | Done | [Open](https://agentdesk-web-theta.vercel.app) |
| 3 | [LLM Gateway](.claude/skills/llm-gateway/SKILL.md) | Routing, caching, rate limits and cost tracking | Not started | - |
| 4 | [EvalForge](.claude/skills/evalforge/SKILL.md) | Prompt and model regression testing | Not started | - |
| 5 | [PropScout](.claude/skills/propscout/SKILL.md) | Property data pipeline and plain-English search | Not started | - |
| 6 | [SensorSense](.claude/skills/sensorsense/SKILL.md) | IoT telemetry and anomaly alerts | Not started | - |
| 7 | [AskDB](.claude/skills/askdb/SKILL.md) | Plain English to read-only SQL | Not started | - |
| 8 | [CodeSentry](.claude/skills/codesentry/SKILL.md) | AI pull request reviewer | Not started | - |
| 9 | [MeetScribe](.claude/skills/meetscribe/SKILL.md) | Audio transcription, summaries and action items | Not started | - |
| 10 | [RideFlow](.claude/skills/rideflow/SKILL.md) | Ride dispatch with simulated drivers and demand forecast | Not started | - |

## Layout

```
apps/<slug>/web/    Next.js + TypeScript + Tailwind
apps/<slug>/api/    FastAPI (Python) or Node
docs/               progress and build notes
.github/workflows/  CI
```

Each app is self-contained, with no shared workspace packages, so each folder deploys on its own.

## Working on this repo

- [CLAUDE.md](CLAUDE.md): engineering, security and testing rules for every project
- [SETUP.md](SETUP.md): accounts, tools and environment variables
- [docs/KIT.md](docs/KIT.md): how the build kit is used with Claude Code

Secrets live in untracked `.env` files and Vercel environment variables, never in the repository.
