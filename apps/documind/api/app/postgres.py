"""Postgres implementation of Repository.

One short connection per operation: the Supabase transaction pooler does the pooling.
Prepared statements are off because that pooler does not support them.
"""

from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from uuid import UUID

import psycopg
from psycopg.rows import dict_row

from app.chunking import Chunk
from app.repository import Document, DocumentLimitReached, Job, NewDocument, SessionExpired

# Part of every statement that touches a visitor's data. Expiry is checked here, in the
# database, because the cleanup job runs only once a day.
LIVE_SESSION = """exists (select 1 from documind.sessions s
    where s.token_hash = %(session)s and s.expires_at > now())"""

CREATE_SESSION = """
insert into documind.sessions (token_hash, expires_at)
values (%(session)s, now() + %(ttl)s)
returning expires_at
"""

SESSION_IS_LIVE = f"select {LIVE_SESSION} as live"

# The row lock stops two parallel uploads from both passing the document limit.
LOCK_SESSION = """
select 1 from documind.sessions
where token_hash = %(session)s and expires_at > now()
for update
"""

COUNT_DOCUMENTS = f"""
select count(*) as n from documind.documents
where session_hash = %(session)s and status <> 'failed' and {LIVE_SESSION}
"""

INSERT_DOCUMENT = f"""
insert into documind.documents (id, session_hash, name, mime, size_bytes, storage_path)
select %(id)s, %(session)s, %(name)s, %(mime)s, %(size_bytes)s, %(storage_path)s
where {LIVE_SESSION}
"""

INSERT_JOB = f"""
insert into documind.jobs (document_id)
select d.id from documind.documents d
where d.id = %(id)s and d.session_hash = %(session)s and {LIVE_SESSION}
"""

SELECT_DOCUMENTS = f"""
select d.id, d.name, d.status, d.pages, d.is_demo, j.error,
       coalesce(j.cursor, 0) as chunks_done, j.total as chunks_total
from documind.documents d
left join documind.jobs j on j.document_id = d.id
where (d.session_hash = %(session)s or d.is_demo) and {LIVE_SESSION}
"""

LIST_DOCUMENTS = SELECT_DOCUMENTS + " order by d.created_at, d.id"

GET_DOCUMENT = SELECT_DOCUMENTS + " and d.id = %(id)s"

# Demo documents have a null session_hash, so no visitor can claim or change them.
CLAIM_JOB = f"""
update documind.jobs j
set lease_token = %(lease)s,
    lease_until = now() + make_interval(secs => %(seconds)s),
    updated_at = now()
from documind.documents d
where j.document_id = %(id)s and d.id = j.document_id
  and d.session_hash = %(session)s and d.status in ('pending', 'processing')
  and (j.lease_until is null or j.lease_until < now())
  and {LIVE_SESSION}
returning j.cursor, d.name, d.mime, d.storage_path
"""

# Matching the lease and the old cursor means a late, superseded request saves nothing.
ADVANCE_JOB = f"""
update documind.jobs j
set cursor = %(new_cursor)s, total = %(total)s, error = null,
    lease_token = null, lease_until = null, updated_at = now()
from documind.documents d
where j.document_id = %(id)s and d.id = j.document_id
  and d.session_hash = %(session)s
  and j.lease_token = %(lease)s and j.cursor = %(cursor)s
  and {LIVE_SESSION}
"""

# Runs in the same transaction as ADVANCE_JOB, and only after it matched. One statement for
# the whole batch: executemany would use pipeline mode, which the transaction pooler does
# not support. unnest turns the four parallel arrays back into rows.
INSERT_CHUNKS = f"""
insert into documind.chunks (document_id, ordinal, page, text, embedding)
select d.id, c.ordinal, c.page, c.text, c.embedding::extensions.vector
from documind.documents d
cross join unnest(
    %(ordinals)s::int[], %(chunk_pages)s::int[], %(texts)s::text[], %(embeddings)s::text[]
) as c (ordinal, page, text, embedding)
where d.id = %(id)s and d.session_hash = %(session)s and {LIVE_SESSION}
"""

SET_PROGRESS = f"""
update documind.documents
set status = %(status)s, pages = %(pages)s
where id = %(id)s and session_hash = %(session)s and {LIVE_SESSION}
"""

RELEASE_JOB = f"""
update documind.jobs j
set lease_token = null, lease_until = null, updated_at = now()
from documind.documents d
where j.document_id = %(id)s and d.id = j.document_id
  and d.session_hash = %(session)s and j.lease_token = %(lease)s
  and {LIVE_SESSION}
"""

FAIL_JOB = f"""
update documind.jobs j
set error = %(error)s, lease_token = null, lease_until = null, updated_at = now()
from documind.documents d
where j.document_id = %(id)s and d.id = j.document_id
  and d.session_hash = %(session)s and j.lease_token = %(lease)s
  and {LIVE_SESSION}
"""

FAIL_DOCUMENT = f"""
update documind.documents set status = 'failed'
where id = %(id)s and session_hash = %(session)s and {LIVE_SESSION}
"""


class PostgresRepository:
    def __init__(self, url: str) -> None:
        self._url = url

    @asynccontextmanager
    async def _transaction(self):
        # Leaving the block commits; an exception rolls back.
        async with await psycopg.AsyncConnection.connect(
            self._url, prepare_threshold=None, row_factory=dict_row, connect_timeout=10
        ) as connection:
            yield connection

    async def create_session(self, session: str, ttl: timedelta) -> datetime:
        async with self._transaction() as db:
            cursor = await db.execute(CREATE_SESSION, {"session": session, "ttl": ttl})
            return (await cursor.fetchone())["expires_at"]

    async def session_is_live(self, session: str) -> bool:
        async with self._transaction() as db:
            cursor = await db.execute(SESSION_IS_LIVE, {"session": session})
            return (await cursor.fetchone())["live"]

    async def create_document(self, session: str, document: NewDocument, limit: int) -> None:
        values = {"session": session, **vars(document)}
        async with self._transaction() as db:
            if await (await db.execute(LOCK_SESSION, values)).fetchone() is None:
                raise SessionExpired
            count = await (await db.execute(COUNT_DOCUMENTS, values)).fetchone()
            if count["n"] >= limit:
                raise DocumentLimitReached
            await db.execute(INSERT_DOCUMENT, values)
            await db.execute(INSERT_JOB, values)

    async def list_documents(self, session: str) -> list[Document]:
        async with self._transaction() as db:
            cursor = await db.execute(LIST_DOCUMENTS, {"session": session})
            return [Document(**row) for row in await cursor.fetchall()]

    async def get_document(self, session: str, document_id: UUID) -> Document | None:
        async with self._transaction() as db:
            cursor = await db.execute(GET_DOCUMENT, {"session": session, "id": document_id})
            row = await cursor.fetchone()
            return Document(**row) if row else None

    async def claim_job(
        self, session: str, document_id: UUID, lease: UUID, seconds: int
    ) -> Job | None:
        values = {"session": session, "id": document_id, "lease": lease, "seconds": seconds}
        async with self._transaction() as db:
            row = await (await db.execute(CLAIM_JOB, values)).fetchone()
            return Job(**row) if row else None

    async def save_batch(
        self,
        session: str,
        document_id: UUID,
        lease: UUID,
        cursor: int,
        chunks: list[Chunk],
        vectors: list[list[float]],
        total: int,
        pages: int,
    ) -> bool:
        done = cursor + len(chunks)
        values = {
            "session": session,
            "id": document_id,
            "lease": lease,
            "cursor": cursor,
            "new_cursor": done,
            "total": total,
            "pages": pages,
            "status": "ready" if done >= total else "processing",
            "ordinals": [chunk.ordinal for chunk in chunks],
            "chunk_pages": [chunk.page for chunk in chunks],
            "texts": [chunk.text for chunk in chunks],
            # pgvector's text form: [1.0, 2.0]
            "embeddings": [str(vector) for _, vector in zip(chunks, vectors, strict=True)],
        }
        async with self._transaction() as db:
            if (await db.execute(ADVANCE_JOB, values)).rowcount != 1:
                return False
            inserted = (await db.execute(INSERT_CHUNKS, values)).rowcount
            if inserted != len(chunks):
                # Raising rolls back the cursor advance too.
                raise RuntimeError(f"inserted {inserted} of {len(chunks)} chunks")
            await db.execute(SET_PROGRESS, values)
        return True

    async def release_job(self, session: str, document_id: UUID, lease: UUID) -> None:
        async with self._transaction() as db:
            await db.execute(RELEASE_JOB, {"session": session, "id": document_id, "lease": lease})

    async def fail_document(self, session: str, document_id: UUID, lease: UUID, error: str) -> None:
        values = {"session": session, "id": document_id, "lease": lease, "error": error}
        async with self._transaction() as db:
            if (await db.execute(FAIL_JOB, values)).rowcount == 1:
                await db.execute(FAIL_DOCUMENT, values)
