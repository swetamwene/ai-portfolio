# Setup (Sweta does the logins herself)

## Accounts (all free tiers)
GitHub, Vercel (Hobby), Supabase, Google AI Studio (Gemini key), Groq (project 9), Mapbox (project 10).

## Local tools
Git, Node.js LTS, Python 3.12, GitHub CLI, Vercel CLI (`npm i -g vercel`), Claude Code.

## Logins
```
gh auth login
vercel login
```

## Connectors (MCP) in Claude Code
```
claude mcp add --transport http vercel https://mcp.vercel.com
claude mcp add --transport http supabase https://mcp.supabase.com/mcp
```
Then run `/mcp` inside Claude Code and authorise both. GitHub needs no connector: `gh` covers it.
Optional: Figma and Google Drive, from claude.ai connector settings.

## Skills
- Claude Code: run `/plugin` and, from the official marketplace, install `frontend-design` and `skill-creator` if listed.
- claude.ai app: enable what her account offers from frontend-design, skill-creator, deep-research, docs, pdf, docx, pptx, xlsx, and the browser and computer-use skills.
- The 10 project skills in `.claude/skills/` load automatically in this folder.

## Keys to have ready (put in `.env`, never in chat)
```
GEMINI_API_KEY=
DATABASE_URL=            # Supabase transaction pooler string
SUPABASE_URL=
SUPABASE_SERVICE_ROLE_KEY=   # server only
UPSTASH_REDIS_REST_URL=
UPSTASH_REDIS_REST_TOKEN=
GROQ_API_KEY=
NEXT_PUBLIC_MAPBOX_TOKEN=    # public token, restrict it by URL
```
