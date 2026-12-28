-- DocuMind: initial schema. Applied by scripts/migrate.py inside one transaction.

-- Supabase keeps extensions in their own schema. Creating it first is a no-op there and
-- lets the same file run on a plain Postgres in CI.
create schema if not exists extensions;
create extension if not exists vector with schema extensions;

create schema documind;

create table documind.schema_migrations (
    version    text primary key,
    applied_at timestamptz not null default now()
);

-- Anonymous visitor. Only the SHA-256 of the browser's token is stored.
create table documind.sessions (
    token_hash text primary key,
    created_at timestamptz not null default now(),
    expires_at timestamptz not null
);
-- The daily cleanup finds expired sessions.
create index sessions_expires_at_idx on documind.sessions (expires_at);

-- A document lives as long as its session. Demo documents have no session and never expire.
create table documind.documents (
    id           uuid primary key,
    session_hash text references documind.sessions (token_hash) on delete cascade,
    name         text not null check (char_length(name) between 1 and 200),
    mime         text not null check (mime in ('application/pdf', 'text/plain', 'text/markdown')),
    size_bytes   integer not null check (size_bytes > 0),
    storage_path text not null unique,
    status       text not null default 'pending'
                 check (status in ('pending', 'processing', 'ready', 'failed')),
    pages        integer,
    is_demo      boolean not null default false,
    created_at   timestamptz not null default now(),
    check (is_demo = (session_hash is null))
);
-- Every listing and search is scoped to one session.
create index documents_session_hash_idx on documind.documents (session_hash);

create table documind.chunks (
    id          bigint generated always as identity primary key,
    document_id uuid not null references documind.documents (id) on delete cascade,
    ordinal     integer not null,
    page        integer not null check (page >= 1),
    text        text not null,
    -- 768 = the output size requested from gemini-embedding-2. Changing model or size
    -- means a new migration and re-embedding every chunk.
    embedding   extensions.vector(768) not null,
    tsv         tsvector generated always as (to_tsvector('english', text)) stored,
    -- Also the index for "chunks of this document".
    unique (document_id, ordinal)
);
-- Full-text search.
create index chunks_tsv_idx on documind.chunks using gin (tsv);
-- No vector index on purpose: a search covers only a few documents, so an exact scan is
-- fast and accurate, while a filtered approximate (HNSW) search can miss rows.

-- Ingestion progress: one row per document.
create table documind.jobs (
    document_id uuid primary key references documind.documents (id) on delete cascade,
    cursor      integer not null default 0,  -- chunks stored so far
    total       integer,                     -- known after the first batch
    error       text,
    lease_token uuid,                        -- which request is working on the job
    lease_until timestamptz,
    updated_at  timestamptz not null default now()
);

create table documind.queries (
    id           bigint generated always as identity primary key,
    session_hash text not null references documind.sessions (token_hash) on delete cascade,
    question     text not null,
    chunk_ids    bigint[] not null default '{}',
    refused      boolean not null default false,
    latency_ms   integer,
    tokens_in    integer,
    tokens_out   integer,
    cost_usd     numeric(12, 8),
    created_at   timestamptz not null default now()
);
create index queries_session_hash_idx on documind.queries (session_hash);

create table documind.eval_runs (
    id         bigint generated always as identity primary key,
    created_at timestamptz not null default now(),
    config     jsonb not null,
    metrics    jsonb not null,
    results    jsonb not null
);

-- RLS with no policies: nothing is readable through Supabase client keys. The API connects
-- as the table owner, which bypasses RLS, so its own queries enforce session isolation.
alter table documind.schema_migrations enable row level security;
alter table documind.sessions enable row level security;
alter table documind.documents enable row level security;
alter table documind.chunks enable row level security;
alter table documind.jobs enable row level security;
alter table documind.queries enable row level security;
alter table documind.eval_runs enable row level security;
