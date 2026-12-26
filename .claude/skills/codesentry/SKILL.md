---
name: codesentry
description: Build or change the CodeSentry GitHub pull request review service in apps/codesentry.
---
# CodeSentry: AI pull request reviewer

A GitHub App that reviews pull requests and posts focused inline comments.

Follow CLAUDE.md. Code lives in `apps/codesentry/`. DB schema: `codesentry`.

## Stack
FastAPI, GitHub App webhooks, Supabase job table, Gemini, Next.js.

## Build order
1. GitHub App with least permissions; Sweta creates it and stores the keys.
2. Verify the webhook signature; deduplicate by delivery id.
3. Acknowledge fast, then process the diff in chunks.
4. Structured findings; keep only those mapping to real diff lines.
5. Post one review; never run the PR code.
6. Dashboard with demo PRs.

## Data model
- deliveries(id unique)
- reviews(id, repo, pr, sha, state)
- findings(review_id, path, line, severity, body, feedback)

## API
- POST /v1/webhooks/github
- GET /v1/reviews
- GET /v1/reviews/{id}

## Animated frontend
- Review timeline with diff lines highlighting as findings appear.

## Deployment notes
- Install on her own test repo only. The public dashboard shows only demo data.

## Tests and evals (required to call it done)
- Signature, replay and line-mapping tests.
- 10 PRs with seeded bugs; report found and false positives.

## Interview talking points
- Webhook security
- Untrusted input and prompt injection
- Reducing noise
- Async processing
