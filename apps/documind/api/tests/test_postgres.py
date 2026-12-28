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
from app.repository import DocumentLimitReached, NewDocument, QueryRecord, SessionExpired
from scripts.migrate import migrate
from scripts.seed_demo import DemoFile, replace_demo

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


def one_hot(position):
    return [1.0 if i == position else 0.0 for i in range(768)]


async def ready_document(repo, session, texts, positions):
    await repo.create_session(session, timedelta(hours=1))
    document = new_document()
    await repo.create_document(session, document, limit=3)
    lease = uuid4()
    await repo.claim_job(session, document.id, lease, 60)
    chunks = [Chunk(i, i + 1, text) for i, text in enumerate(texts)]
    vectors = [one_hot(p) for p in positions]
    assert await repo.save_batch(
        session, document.id, lease, 0, chunks, vectors, len(chunks), len(chunks)
    )
    return document.id


TEXTS = ["Descaling the kettle needs vinegar.", "Penguins are counted at dawn."]


def test_vector_and_text_search(repo):
    async def go():
        await ready_document(repo, "me", TEXTS, [0, 1])
        nearest = await repo.search_vector("me", one_hot(1), False, 10)
        assert [h.page for h in nearest] == [2, 1]
        assert nearest[0].similarity == pytest.approx(1.0)
        assert nearest[1].similarity == pytest.approx(0.0)
        # Any word is enough, stemmed; requiring all of them would match nothing.
        [hit] = await repo.search_text("me", "How do I descale a submarine?", one_hot(1), False, 10)
        assert (hit.page, hit.document) == (1, "a.txt")
        for question in ("zeppelin", "the of and", "'; drop table x; -- | & !"):
            assert await repo.search_text("me", question, one_hot(0), False, 10) == []

    run(go())


def test_search_stays_inside_the_session_and_its_expiry(repo):
    async def go():
        await ready_document(repo, "owner", TEXTS, [0, 1])
        await repo.create_session("other", timedelta(hours=1))
        for demo in (False, True):
            assert await repo.search_vector("other", one_hot(0), demo, 10) == []
            assert await repo.search_text("other", "kettle", one_hot(0), demo, 10) == []
        expire("owner")
        assert await repo.search_vector("owner", one_hot(0), False, 10) == []
        assert await repo.search_text("owner", "kettle", one_hot(0), False, 10) == []

    run(go())


def test_demo_search_sees_only_demo_documents(repo):
    async def go():
        document_id = await ready_document(repo, "seed", TEXTS, [0, 1])
        execute(
            "update documind.documents set is_demo = true, session_hash = null where id = %s",
            document_id,
        )
        await ready_document(repo, "me", ["My own kettle notes."], [2])
        demo = await repo.search_vector("me", one_hot(0), True, 10)
        own = await repo.search_vector("me", one_hot(0), False, 10)
        assert sorted(h.text for h in demo) == sorted(TEXTS)
        assert [h.text for h in own] == ["My own kettle notes."]

    run(go())


def demo_file(name, texts):
    chunks = [Chunk(i, 1, text) for i, text in enumerate(texts)]
    return DemoFile(name, "text/markdown", 10, 1, chunks)


def test_seeding_replaces_the_demo_and_leaves_visitors_alone(repo):
    async def go():
        own_id = await ready_document(repo, "me", ["My own kettle notes."], [2])
        replace_demo(URL, [demo_file("old.md", TEXTS)], [[one_hot(0), one_hot(1)]])
        replace_demo(URL, [demo_file("new.md", TEXTS[:1])], [[one_hot(0)]])
        documents = {d.name: d for d in await repo.list_documents("me")}
        assert set(documents) == {"a.txt", "new.md"} and documents["a.txt"].id == own_id
        demo = documents["new.md"]
        assert (demo.is_demo, demo.status, demo.chunks_done, demo.chunks_total) == (
            True,
            "ready",
            1,
            1,
        )
        [hit] = await repo.search_text("me", "kettle", one_hot(0), True, 10)
        assert (hit.document, hit.page) == ("new.md", 1)
        assert await repo.claim_job("me", demo.id, uuid4(), 60) is None  # nobody can change it

        # A failure part way through keeps the old set.
        with pytest.raises(ValueError):
            replace_demo(URL, [demo_file("broken.md", TEXTS)], [[one_hot(0)]])
        assert "new.md" in {d.name for d in await repo.list_documents("me")}

    run(go())


def test_record_query(repo):
    record = QueryRecord("why?", [1, 2], False, 12, 100, 20, 0.00008)

    async def go():
        await repo.create_session("me", timedelta(hours=1))
        await repo.record_query("me", record)
        expire("me")
        await repo.record_query("me", record)

    run(go())
    assert execute("select question, chunk_ids, tokens_out from documind.queries") == [
        ("why?", [1, 2], 20)
    ]


def test_cleanup_finds_and_deletes_only_long_expired_sessions(repo):
    async def go():
        for name in ("old", "recent", "live"):
            await session_with_document(repo, name)
        age = "update documind.sessions set expires_at = now() - %s::interval where token_hash = %s"
        execute(age, "1 day", "old")
        execute(age, "1 minute", "recent")
        sessions, paths = await repo.expired_sessions(timedelta(hours=2), 10)
        assert sessions == ["old"] and len(paths) == 1
        # Even if asked to, it never deletes a live session.
        assert await repo.delete_expired_sessions(["old", "live"]) == 1

    run(go())
    left = execute("select token_hash from documind.sessions order by 1")
    assert left == [("live",), ("recent",)]
    assert execute("select count(*) from documind.documents") == [(2,)]
