---
name: documind
description: Build or change the DocuMind RAG app (cited document Q&A with hybrid search and evals) in apps/documind.
---
# DocuMind: cited document Q&A

Upload documents, ask questions, get answers that cite the exact passages, or say the answer is not there.

Follow CLAUDE.md. Code lives in `apps/documind/`. DB schema: `documind`.

## Stack
FastAPI, Supabase Postgres + pgvector + full-text search, Supabase Storage, Upstash Redis, Gemini, Next.js.

## Build order
1. Direct-to-storage upload of PDF/TXT/MD with type and size limits.
2. Resumable ingestion in batches: extract, chunk with page numbers, embed; job status in Postgres.
3. Hybrid retrieval: vector + full-text, merged with reciprocal rank fusion.
4. Streaming answer (SSE) with citations; refuse when evidence is weak.
5. Per-session document isolation and a seeded demo corpus.
6. Eval page comparing vector-only and hybrid.

## Data model
- documents(id, session_id, name, status, pages)
- chunks(id, document_id, page, text, embedding vector, tsv)
- jobs(id, document_id, cursor, state, error)
- queries(id, question, chunk_ids, latency_ms, tokens)

## API
- POST /v1/uploads (signed URL)
- POST /v1/documents/{id}/ingest (processes next batch)
- GET /v1/documents/{id}
- POST /v1/ask (SSE)
- GET /v1/evals/latest

## Animated frontend
- Ingestion progress: pages turning into chunks.
- Retrieval view: candidate chunks ranking, then lines linking answer sentences to sources.

## Deployment notes
- Embedding dimension must match the chosen model; record it in the migration.
- Keep PDF parsing libraries light.

## Tests and evals (required to call it done)
- 30+ question set over the demo corpus, including unanswerable ones.
- Report retrieval hit rate@5, citation correctness and refusal accuracy.
- Test that one session cannot read another session's documents.

## Interview talking points
- Chunking choices
- Why hybrid search
- Hallucination control
- Prompt injection from uploaded documents
