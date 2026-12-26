"""Upload and ingestion through the API, with fake database, storage and model."""

from uuid import uuid4

import pytest
from fakes import (
    FakeCounter,
    FakeEmbedder,
    FakeGenerator,
    FakeRepository,
    FakeStorage,
    make_pdf,
)
from fastapi.testclient import TestClient

from app import limits
from app.config import Settings
from app.main import create_app
from app.providers.base import ProviderError, ProviderRateLimited


class World:
    def __init__(self):
        self.repo, self.storage, self.embedder = FakeRepository(), FakeStorage(), FakeEmbedder()
        self.generator, self.counter = FakeGenerator(), FakeCounter()
        app = create_app(
            Settings(), self.repo, self.storage, self.embedder, self.generator, self.counter
        )
        self.client = TestClient(app)

    def visitor(self):
        token = self.client.post("/v1/sessions").json()["token"]
        return {"X-Session-Token": token}

    def upload(self, headers, name="notes.txt", data=b"Some notes."):
        response = self.client.post(
            "/v1/uploads", json={"name": name, "size": len(data)}, headers=headers
        )
        assert response.status_code == 201, response.text
        body = response.json()
        path = body["upload_url"].split("/")[-1].split("?")[0]
        self.storage.objects[path] = data  # what the browser's PUT would do
        return body["document_id"]

    def ingest(self, headers, document_id):
        return self.client.post(f"/v1/documents/{document_id}/ingest", headers=headers)


@pytest.fixture
def world():
    return World()


def code(response):
    return response.json()["error"]["code"]


LONG_TEXT = ("A sentence about kettles. " * 2000).encode()  # needs more than one batch


def test_upload_and_ingest_a_pdf(world):
    me = world.visitor()
    document_id = world.upload(me, "Guide.PDF", make_pdf(["alpha", "beta"]))
    body = world.ingest(me, document_id).json()
    assert (body["status"], body["pages"], body["chunks_done"], body["chunks_total"]) == (
        "ready",
        2,
        2,
        2,
    )
    assert [c.page for c, _ in world.repo.chunks[list(world.repo.chunks)[0]]] == [1, 2]


def test_ingestion_resumes_in_batches_without_gaps_or_repeats(world):
    me = world.visitor()
    document_id = world.upload(me, data=LONG_TEXT)
    statuses = []
    while not statuses or statuses[-1] == "processing":
        statuses.append(world.ingest(me, document_id).json()["status"])
    stored = next(iter(world.repo.chunks.values()))
    assert len(statuses) > 1 and statuses[-1] == "ready"
    assert [c.ordinal for c, _ in stored] == list(range(len(stored)))
    assert sum(world.embedder.calls) == len(stored)
    assert max(world.embedder.calls) <= limits.INGEST_BATCH
    # Calling again after it is done embeds nothing.
    world.ingest(me, document_id)
    assert sum(world.embedder.calls) == len(stored)


@pytest.mark.parametrize(
    ("error", "status", "error_code"),
    [
        (ProviderRateLimited("quota"), 429, "model_rate_limited"),
        (ProviderError("down"), 502, "model_unavailable"),
    ],
)
def test_model_failure_keeps_progress_and_can_be_retried(world, error, status, error_code):
    me = world.visitor()
    document_id = world.upload(me, data=LONG_TEXT)
    first = world.ingest(me, document_id).json()["chunks_done"]
    world.embedder.error = error
    response = world.ingest(me, document_id)
    assert (response.status_code, code(response)) == (status, error_code)
    world.embedder.error = None
    assert world.ingest(me, document_id).json()["chunks_done"] > first


def test_ingest_before_the_file_arrives(world):
    me = world.visitor()
    document_id = world.upload(me)
    world.storage.objects.clear()
    response = world.ingest(me, document_id)
    assert (response.status_code, code(response)) == (409, "not_uploaded")


def test_a_busy_job_is_not_processed_twice(world):
    me = world.visitor()
    document_id = world.upload(me)
    next(iter(world.repo.docs.values()))["lease"] = uuid4()
    response = world.ingest(me, document_id)
    assert (response.status_code, code(response)) == (409, "already_processing")


@pytest.mark.parametrize(
    "data",
    [b"%PDF-1.4 broken", b"x" * (limits.MAX_FILE_BYTES + 1)],
    ids=["damaged", "bigger-than-declared"],
)
def test_bad_file_fails_the_document(world, data):
    me = world.visitor()
    document_id = world.upload(me, "a.pdf")
    world.storage.objects[next(iter(world.storage.objects))] = data
    body = world.ingest(me, document_id).json()
    assert body["status"] == "failed" and body["error"]
    assert world.embedder.calls == []


def test_too_many_chunks_fails_before_spending_quota(world):
    me = world.visitor()
    document_id = world.upload(me, data=("word " * 100_000).encode())
    assert world.ingest(me, document_id).json()["status"] == "failed"
    assert world.embedder.calls == []


@pytest.mark.parametrize(
    ("name", "size", "status", "error_code"),
    [
        ("run.exe", 10, 415, "unsupported_type"),
        ("big.pdf", limits.MAX_FILE_BYTES + 1, 413, "file_too_large"),
        ("empty.txt", 0, 422, "invalid_request"),
        ("x" * 201 + ".txt", 10, 422, "invalid_request"),
    ],
)
def test_upload_limits(world, name, size, status, error_code):
    response = world.client.post(
        "/v1/uploads", json={"name": name, "size": size}, headers=world.visitor()
    )
    assert (response.status_code, code(response)) == (status, error_code)


def test_document_limit_per_session(world):
    me = world.visitor()
    for _ in range(limits.MAX_DOCUMENTS_PER_SESSION):
        world.upload(me)
    response = world.client.post("/v1/uploads", json={"name": "a.txt", "size": 1}, headers=me)
    assert (response.status_code, code(response)) == (409, "document_limit")


def test_storage_path_never_uses_the_file_name(world):
    world.upload(world.visitor(), "../../secret plan.md")
    [path] = world.storage.objects
    assert path.endswith(".md") and "secret" not in path and "/" not in path


def test_one_session_cannot_read_or_process_anothers_document(world):
    owner, other = world.visitor(), world.visitor()
    document_id = world.upload(owner)
    assert world.client.get(f"/v1/documents/{document_id}", headers=other).status_code == 404
    assert world.client.get("/v1/documents", headers=other).json() == []
    assert world.ingest(other, document_id).status_code == 404
    assert world.embedder.calls == []


def test_expired_session_is_rejected_everywhere(world):
    me = world.visitor()
    document_id = world.upload(me)
    world.repo.expire_all()
    for response in (
        world.client.get("/v1/documents", headers=me),
        world.client.get(f"/v1/documents/{document_id}", headers=me),
        world.ingest(me, document_id),
        world.client.post("/v1/uploads", json={"name": "a.txt", "size": 1}, headers=me),
    ):
        assert (response.status_code, code(response)) == (401, "session_expired")


@pytest.mark.parametrize("headers", [{}, {"X-Session-Token": "made-up"}])
def test_missing_or_unknown_token(world, headers):
    assert world.client.get("/v1/documents", headers=headers).status_code == 401


def test_only_the_token_hash_is_stored(world):
    token = world.visitor()["X-Session-Token"]
    assert token not in world.repo.sessions and len(next(iter(world.repo.sessions))) == 64
