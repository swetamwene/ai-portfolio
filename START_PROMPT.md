# First prompt (paste into Claude Code in this folder)

```
Read CLAUDE.md and SETUP.md, then check my setup: tools installed, gh and vercel logged in,
connectors working. Tell me what is missing and wait until I fix it. Do not ask me to paste
secrets into chat.

Then turn this folder into one git repo, create a PUBLIC GitHub repo called ai-portfolio with
gh, add .gitignore (keep .env out), CI, root README and docs/PROGRESS.md, and push.

Build the projects one at a time, in this order, using the matching skill for each:
documind, agentdesk, llm-gateway, evalforge, propscout, sensorsense, askdb, codesentry,
meetscribe, rideflow.

For each: propose a short plan, build the API with tests, then the animated frontend, run it
locally, commit and push, deploy api and web with the Vercel CLI from their own folders
(`vercel link`, `vercel env add`, `vercel deploy --prod`), verify the live URL, finish the
definition of done in CLAUDE.md. No custom domain.

Work without asking about routine choices. Stop and ask before anything that costs money,
deletes data, or needs a secret from me. After each project, show me the live URL and explain
the three most important design decisions, then continue.
```

# Resume prompt (new session)

```
Read CLAUDE.md and docs/PROGRESS.md, check git status, and continue from the next step.
```
