"""One ingestion step: embed and save the next batch of a document's chunks.

The browser calls this until the document is ready. Text is re-extracted on every call;
chunking is deterministic, so the saved cursor points at the same chunk each time. That
costs some CPU but avoids storing half-processed text.
"""

import asyncio
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from uuid import UUID, uuid4

from app import limits
from app.chunking import Chunk, chunk_pages
from app.errors import ApiError
from app.extract import UnreadableDocument, extract_pages
from app.providers.base import Embedder, ProviderError, ProviderRateLimited
from app.repository import Document, Job, Repository
from app.storage import ObjectNotFound, ObjectTooLarge, Storage, StorageError

# Given a chunk count, holds that much embedding quota while the block runs.
Quota = Callable[[int], AbstractAsyncContextManager]


async def ingest_next_batch(
    repo: Repository,
    storage: Storage,
    embedder: Embedder,
    quota: Quota,
    session: str,
    document_id: UUID,
) -> Document:
    lease = uuid4()
    job = await repo.claim_job(session, document_id, lease, limits.LEASE_SECONDS)
    if job is None:
        document = await _require_document(repo, session, document_id)
        if document.status in ("ready", "failed"):
            return document
        raise ApiError(409, "already_processing", "This document is already being processed.")

    try:
        await _process(repo, storage, embedder, quota, session, document_id, lease, job)
    except UnreadableDocument as exc:  # permanent: retrying the same file cannot help
        await repo.fail_document(session, document_id, lease, str(exc))
    except Exception as exc:  # temporary: free the job so the next call can retry
        await repo.release_job(session, document_id, lease)
        raise _api_error(exc) from exc
    return await _require_document(repo, session, document_id)


async def _process(
    repo: Repository,
    storage: Storage,
    embedder: Embedder,
    quota: Quota,
    session: str,
    document_id: UUID,
    lease: UUID,
    job: Job,
) -> None:
    try:
        data = await storage.download(job.storage_path, limits.MAX_FILE_BYTES)
    except ObjectTooLarge as exc:
        raise UnreadableDocument("The file is larger than the upload limit.") from exc

    # Parsing is CPU work; a thread keeps the event loop responsive.
    pages, chunks = await asyncio.to_thread(_parse, data, job.mime)
    batch = chunks[job.cursor : job.cursor + limits.INGEST_BATCH]
    async with quota(len(batch)):
        vectors = await embedder.embed_documents(job.name, [chunk.text for chunk in batch])
    saved = await repo.save_batch(
        session, document_id, lease, job.cursor, batch, vectors, len(chunks), pages
    )
    if not saved:
        raise ApiError(409, "lease_lost", "Processing was taken over. Try again.")


def _parse(data: bytes, mime: str) -> tuple[int, list[Chunk]]:
    pages = extract_pages(data, mime, limits.MAX_PAGES)
    chunks = chunk_pages(pages)
    if len(chunks) > limits.MAX_CHUNKS:
        raise UnreadableDocument("The document is too long for this demo.")
    return len(pages), chunks


async def _require_document(repo: Repository, session: str, document_id: UUID) -> Document:
    document = await repo.get_document(session, document_id)
    if document is None:  # unknown, expired and "someone else's" look the same
        raise ApiError(404, "not_found", "Document not found.")
    return document


def _api_error(exc: Exception) -> Exception:
    if isinstance(exc, ProviderRateLimited):
        message = "The model quota is used up for now. Progress is saved; try again shortly."
        return ApiError(429, "model_rate_limited", message, {"Retry-After": "60"})
    if isinstance(exc, ProviderError):
        return ApiError(502, "model_unavailable", "The model service failed. Try again.")
    if isinstance(exc, ObjectNotFound):
        return ApiError(409, "not_uploaded", "The file has not been uploaded yet.")
    if isinstance(exc, StorageError):
        return ApiError(502, "storage_unavailable", "File storage failed. Try again.")
    return exc
