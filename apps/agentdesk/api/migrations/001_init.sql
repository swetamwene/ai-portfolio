-- AgentDesk: initial schema. Applied by scripts/migrate.py inside one transaction.

create schema agentdesk;

create table agentdesk.schema_migrations (
    version    text primary key,
    applied_at timestamptz not null default now()
);

-- The made-up shop. Shared by every visitor and never changed by the app.

create table agentdesk.customers (
    id   text primary key,
    name text not null
);

create table agentdesk.orders (
    id                 text primary key,
    customer_id        text not null references agentdesk.customers (id),
    item               text not null,
    total_cents        integer not null check (total_cents > 0),
    status             text not null check (status in ('processing', 'shipped', 'delivered', 'lost')),
    -- Ages instead of dates, so "delivered 4 days ago" stays true however old the demo gets.
    ordered_days_ago   integer not null check (ordered_days_ago >= 0),
    delivered_days_ago integer check (delivered_days_ago between 0 and ordered_days_ago),
    final_sale         boolean not null default false,
    check ((status = 'delivered') = (delivered_days_ago is not null))
);
-- Every order lookup is limited to one customer.
create index orders_customer_id_idx on agentdesk.orders (customer_id);

create table agentdesk.policy_articles (
    id    text primary key,
    title text not null,
    body  text not null,
    -- A match in the title counts for more than one in the body.
    tsv   tsvector generated always as (
        setweight(to_tsvector('english', title), 'A') || setweight(to_tsvector('english', body), 'B')
    ) stored
);
-- No index on tsv on purpose: a dozen short articles are read faster in one scan.

-- What visitors create. Deleting a session deletes all of it.

-- Anonymous visitor. Only the SHA-256 of the browser's token is stored.
create table agentdesk.sessions (
    token_hash text primary key,
    created_at timestamptz not null default now(),
    expires_at timestamptz not null
);
-- The daily cleanup finds expired sessions.
create index sessions_expires_at_idx on agentdesk.sessions (expires_at);

create table agentdesk.tickets (
    id           uuid primary key default gen_random_uuid(),
    session_hash text not null references agentdesk.sessions (token_hash) on delete cascade,
    customer_id  text not null references agentdesk.customers (id),
    subject      text not null check (char_length(subject) between 1 and 120),
    body         text not null check (char_length(body) between 1 and 1000),
    status       text not null default 'open'
                 check (status in ('open', 'waiting', 'resolved', 'escalated')),
    created_at   timestamptz not null default now()
);
-- The inbox lists one visitor's tickets.
create index tickets_session_hash_idx on agentdesk.tickets (session_hash);

create table agentdesk.runs (
    id          uuid primary key default gen_random_uuid(),
    -- unique: a ticket is handled once. Pressing "run" again continues the same run.
    ticket_id   uuid not null unique references agentdesk.tickets (id) on delete cascade,
    -- LangGraph's name for the saved state of this run (checkpoints.thread_id).
    thread_id   text not null unique,
    -- stopped: a step failed or the request ended; the run continues from its last checkpoint.
    state       text not null default 'stopped'
                check (state in ('running', 'waiting', 'stopped', 'done')),
    outcome     text check (outcome in ('replied', 'refunded', 'refund_rejected', 'escalated')),
    reply       text,
    lease_token uuid,         -- which request is working on the run
    lease_until timestamptz,
    created_at  timestamptz not null default now(),
    updated_at  timestamptz not null default now(),
    check ((state = 'running') = (lease_token is not null))
);

create table agentdesk.events (
    run_id     uuid not null references agentdesk.runs (id) on delete cascade,
    seq        integer not null,
    node       text,
    type       text not null,
    payload    jsonb not null default '{}',
    created_at timestamptz not null default now(),
    primary key (run_id, seq)  -- also the index for "events of this run, in order"
);

create table agentdesk.approvals (
    id         uuid primary key,  -- chosen by the review step and saved in its checkpoint
    run_id     uuid not null references agentdesk.runs (id) on delete cascade,
    action     jsonb not null,    -- exactly what the person sees and approves
    decision   text check (decision in ('approved', 'rejected')),
    note       text check (char_length(note) <= 300),
    created_at timestamptz not null default now(),
    decided_at timestamptz,
    check ((decision is null) = (decided_at is null))
);
create index approvals_run_id_idx on agentdesk.approvals (run_id);

create table agentdesk.refunds (
    id              uuid primary key default gen_random_uuid(),
    order_id        text not null references agentdesk.orders (id),
    -- The key is the approval itself, so one approval can pay out at most once.
    idempotency_key uuid not null unique references agentdesk.approvals (id) on delete cascade,
    amount_cents    integer not null check (amount_cents > 0),
    created_at      timestamptz not null default now()
);

-- LangGraph's checkpoint tables, as created by langgraph-checkpoint-postgres 3.3.0. They are
-- written out here so that they live in this schema and are created with everything else.
-- tests/test_checkpointer.py compares them with what the package would create.
create table agentdesk.checkpoints (
    thread_id            text not null references agentdesk.runs (thread_id) on delete cascade,
    checkpoint_ns        text not null default '',
    checkpoint_id        text not null,
    parent_checkpoint_id text,
    type                 text,
    checkpoint           jsonb not null,
    metadata             jsonb not null default '{}',
    primary key (thread_id, checkpoint_ns, checkpoint_id)
);

create table agentdesk.checkpoint_blobs (
    thread_id     text not null references agentdesk.runs (thread_id) on delete cascade,
    checkpoint_ns text not null default '',
    channel       text not null,
    version       text not null,
    type          text not null,
    blob          bytea,
    primary key (thread_id, checkpoint_ns, channel, version)
);

create table agentdesk.checkpoint_writes (
    thread_id     text not null references agentdesk.runs (thread_id) on delete cascade,
    checkpoint_ns text not null default '',
    checkpoint_id text not null,
    task_id       text not null,
    idx           integer not null,
    channel       text not null,
    type          text,
    blob          bytea not null,
    task_path     text not null default '',
    primary key (thread_id, checkpoint_ns, checkpoint_id, task_id, idx)
);

-- RLS with no policies: nothing is readable through Supabase client keys. The API connects
-- as the table owner, which bypasses RLS, so its own queries keep visitors apart.
alter table agentdesk.schema_migrations enable row level security;
alter table agentdesk.customers enable row level security;
alter table agentdesk.orders enable row level security;
alter table agentdesk.policy_articles enable row level security;
alter table agentdesk.sessions enable row level security;
alter table agentdesk.tickets enable row level security;
alter table agentdesk.runs enable row level security;
alter table agentdesk.events enable row level security;
alter table agentdesk.approvals enable row level security;
alter table agentdesk.refunds enable row level security;
alter table agentdesk.checkpoints enable row level security;
alter table agentdesk.checkpoint_blobs enable row level security;
alter table agentdesk.checkpoint_writes enable row level security;
