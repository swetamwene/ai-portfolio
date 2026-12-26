"""The real SQL against a throwaway Postgres with pgvector. CI provides one.

Skipped unless TEST_DATABASE_URL is set. It drops the documind schema, so it refuses any
host that is not local.
"""

import asyncio
import os
from datetime import timedelta
from uuid import uuid4

import psycopg
import pytest

from app.chunking import Chunk
from app.loop import loop_factory
from app.postgres import PostgresRepository
from app.repository import DocumentLimitReached, NewDocument, SessionExpired
from scripts.migrate import migrate

URL = os.environ.get("TEST_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")

CHUNKS = [Chunk(0, 1, "kettle"), Chunk(1, 2, "penguin")]
VECTORS = [[0.1] * 768, [0.2] * 768]


@pytest.fixture
def repo():
    host = psycopg.conninfo.conninfo_to_dict(URL).get("host", "")
    assert host in ("localhost", "127.0.0.1"), "tests drop the schema: local databases only"
    with psycopg.connect(URL, autocommit=True) as db:
        db.execute("drop schema if exists documind cascade")
    assert migrate(URL, apply=True) == ["001_init"]
    assert migrate(URL, apply=True) == []  # running twice is safe
    return PostgresRepository(URL)


def run(coroutine):
    return asyncio.run(coroutine, loop_factory=loop_factory())


def execute(sql, *values):
    with psycopg.connect(URL, autocommit=True) as db:
        cursor = db.execute(sql, values)
        return cursor.fetchall() if cursor.description else None


def expire(session):
    execute(
        "update documind.sessions set expires_at = now() - interval '1 s' where token_hash = %s",
        session,
    )


def new_document():
    document_id = uuid4()
    return NewDocument(document_id, "a.txt", "text/plain", 10, f"{document_id}.txt")


async def session_with_document(repo, name):
    await repo.create_session(name, timedelta(hours=1))
    document = new_document()
    await repo.create_document(name, document, limit=3)
    return document.id


def chunk_count():
    return execute("select count(*) from documind.chunks")[0][0]


def test_ingest_round_trip(repo):
    async def go():
        document_id = await session_with_document(repo, "me")
        lease = uuid4()
        assert (await repo.claim_job("me", document_id, lease, 60)).cursor == 0
        assert await repo.claim_job("me", document_id, uuid4(), 60) is None  # leased
        assert await repo.save_batch("me", document_id, lease, 0, CHUNKS[:1], VECTORS[:1], 2, 2)
        assert (await repo.get_document("me", document_id)).status == "processing"
        lease = uuid4()
        assert (await repo.claim_job("me", document_id, lease, 60)).cursor == 1
        # A stale cursor saves nothing.
        assert not await repo.save_batch("me", document_id, lease, 0, CHUNKS[1:], VECTORS[1:], 2, 2)
        assert await repo.save_batch("me", document_id, lease, 1, CHUNKS[1:], VECTORS[1:], 2, 2)
        [document] = await repo.list_documents("me")
        assert (document.status, document.chunks_done, document.chunks_total) == ("ready", 2, 2)

    run(go())
    assert chunk_count() == 2


def test_another_session_sees_and_changes_nothing(repo):
    async def go():
        document_id = await session_with_document(repo, "owner")
        await repo.create_session("other", timedelta(hours=1))
        assert await repo.get_document("other", document_id) is None
        assert await repo.list_documents("other") == []
        assert await repo.claim_job("other", document_id, uuid4(), 60) is None
        lease = uuid4()
        await repo.claim_job("owner", document_id, lease, 60)
        assert not await repo.save_batch("other", document_id, lease, 0, CHUNKS, VECTORS, 2, 2)
        await repo.fail_document("other", document_id, lease, "x")
        await repo.release_job("other", document_id, lease)
        assert (await repo.get_document("owner", document_id)).status == "pending"
        assert await repo.claim_job("owner", document_id, uuid4(), 60) is None  # still leased

    run(go())
    assert chunk_count() == 0


def test_expired_session_is_rejected_by_every_query(repo):
    async def go():
        document_id = await session_with_document(repo, "me")
        lease = uuid4()
        await repo.claim_job("me", document_id, lease, 60)
        expire("me")
        assert not await repo.session_is_live("me")
        assert await repo.list_documents("me") == []
        assert await repo.get_document("me", document_id) is None
        assert not await repo.save_batch("me", document_id, lease, 0, CHUNKS, VECTORS, 2, 2)
        await repo.fail_document("me", document_id, lease, "x")
        await repo.release_job("me", document_id, lease)
        execute("update documind.jobs set lease_until = null")
        assert await repo.claim_job("me", document_id, uuid4(), 60) is None
        with pytest.raises(SessionExpired):
            await repo.create_document("me", new_document(), limit=3)

    run(go())
    assert execute("select status from documind.documents") == [("pending",)]
    assert chunk_count() == 0


def test_limit_failure_and_cascade(repo):
    async def go():
        document_id = await session_with_document(repo, "me")
        with pytest.raises(DocumentLimitReached):
            await repo.create_document("me", new_document(), limit=1)
        lease = uuid4()
        await repo.claim_job("me", document_id, lease, 60)
        await repo.fail_document("me", document_id, lease, "damaged")
        assert (await repo.get_document("me", document_id)).error == "damaged"
        await repo.create_document("me", new_document(), limit=1)  # failed ones do not count

    run(go())
    execute("delete from documind.sessions")
    assert execute("select count(*) from documind.documents") == [(0,)]
    assert execute("select count(*) from documind.jobs") == [(0,)]


async def save_both(repo):
    document_id = await session_with_document(repo, "me")
    lease = uuid4()
    await repo.claim_job("me", document_id, lease, 60)
    return await repo.save_batch("me", document_id, lease, 0, CHUNKS, VECTORS, 2, 2)


def test_batch_is_saved_without_executemany_or_pipeline(repo, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("the transaction pooler does not support pipelining")

    monkeypatch.setattr(psycopg.AsyncCursor, "executemany", forbidden)
    monkeypatch.setattr(psycopg.AsyncConnection, "pipeline", forbidden)
    assert run(save_both(repo))
    rows = execute("select ordinal, page, text from documind.chunks order by ordinal")
    assert rows == [(0, 1, "kettle"), (1, 2, "penguin")]


def test_a_short_insert_rolls_the_whole_batch_back(repo):
    # A trigger that silently skips one row stands in for any partial insert.
    execute("""create function documind.skip_page_two() returns trigger language plpgsql
        as $$ begin if new.page = 2 then return null; end if; return new; end $$""")
    execute("""create trigger skip_page_two before insert on documind.chunks
        for each row execute function documind.skip_page_two()""")
    with pytest.raises(RuntimeError, match="inserted 1 of 2"):
        run(save_both(repo))
    assert chunk_count() == 0
    assert execute("select cursor from documind.jobs") == [(0,)]
