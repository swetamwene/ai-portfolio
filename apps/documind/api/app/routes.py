"""Version 1 routes."""

import hashlib
import secrets
import time
from pathlib import PurePosixPath
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import StreamingResponse

from app import limits
from app.answering import answer_events, retrieve, to_sse
from app.errors import ApiError
from app.ingestion import ingest_next_batch
from app.providers.base import ProviderError, ProviderRateLimited
from app.rate_limit import chunk_quota, client_ip, count_shared, limited
from app.repository import DocumentLimitReached, NewDocument, SessionExpired
from app.schemas import AskIn, CleanupOut, DocumentOut, SessionOut, UploadIn, UploadOut
from app.storage import StorageError

router = APIRouter(prefix="/v1")


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _expired() -> ApiError:
    return ApiError(401, "session_expired", "Your session has expired. Start a new one.")


async def current_session(
    request: Request, x_session_token: Annotated[str, Header(max_length=100)] = ""
) -> str:
    """The caller's session hash. Queries check expiry again; this gives a clear error."""
    session = hash_token(x_session_token)
    if not x_session_token or not await request.app.state.repo.session_is_live(session):
        raise _expired()
    return session


Session = Annotated[str, Depends(current_session)]


# Each route has a per-IP limit as a dependency, so it runs before the session check. The
# shared daily count is taken inside the route, once the session and body are known good.
async def _count_shared(request: Request, action: str) -> None:
    await count_shared(request.app.state.counter, action, time.time())


@router.post("/sessions", status_code=201, dependencies=[limited("session")])
async def create_session(request: Request) -> SessionOut:
    await _count_shared(request, "session")
    token = secrets.token_urlsafe(32)
    expires_at = await request.app.state.repo.create_session(hash_token(token), limits.SESSION_TTL)
    return SessionOut(token=token, expires_at=expires_at)


@router.post("/uploads", status_code=201, dependencies=[limited("upload")])
async def create_upload(request: Request, body: UploadIn, session: Session) -> UploadOut:
    extension = PurePosixPath(body.name).suffix.lower()
    mime = limits.MIME_BY_EXTENSION.get(extension)
    if mime is None:
        raise ApiError(415, "unsupported_type", "Upload a PDF, TXT or MD file.")
    if body.size > limits.MAX_FILE_BYTES:
        raise ApiError(413, "file_too_large", "The file is larger than 4 MB.")

    await _count_shared(request, "upload")
    document_id = uuid4()
    path = f"{document_id}{extension}"  # never the user's file name
    try:
        upload_url = await request.app.state.storage.create_upload_url(path)
        document = NewDocument(document_id, body.name, mime, body.size, path)
        await request.app.state.repo.create_document(
            session, document, limits.MAX_DOCUMENTS_PER_SESSION
        )
    except StorageError as exc:
        raise ApiError(502, "storage_unavailable", "File storage failed. Try again.") from exc
    except SessionExpired as exc:
        raise _expired() from exc
    except DocumentLimitReached as exc:
        raise ApiError(409, "document_limit", "This session already has 3 documents.") from exc
    return UploadOut(document_id=document_id, upload_url=upload_url, content_type=mime)


@router.get("/documents")
async def list_documents(request: Request, session: Session) -> list[DocumentOut]:
    documents = await request.app.state.repo.list_documents(session)
    return [DocumentOut.model_validate(document) for document in documents]


@router.get("/documents/{document_id}")
async def get_document(request: Request, document_id: UUID, session: Session) -> DocumentOut:
    document = await request.app.state.repo.get_document(session, document_id)
    if document is None:
        raise ApiError(404, "not_found", "Document not found.")
    return DocumentOut.model_validate(document)


@router.post("/documents/{document_id}/ingest", dependencies=[limited("ingest")])
async def ingest(request: Request, document_id: UUID, session: Session) -> DocumentOut:
    state = request.app.state
    ip = client_ip(request)

    def quota(chunks: int):
        return chunk_quota(state.counter, ip, chunks, time.time())

    document = await ingest_next_batch(
        state.repo, state.storage, state.embedder, quota, session, document_id
    )
    return DocumentOut.model_validate(document)


@router.post("/ask", dependencies=[limited("ask")])
async def ask(request: Request, body: AskIn, session: Session) -> StreamingResponse:
    """Server-sent events: retrieval, token..., then done, refused or error."""
    started = time.perf_counter()
    await _count_shared(request, "ask")
    state = request.app.state
    # Search before the stream starts, so these failures are ordinary HTTP errors.
    try:
        retrieval = await retrieve(state.repo, state.embedder, session, body.question, body.demo)
    except ProviderRateLimited as exc:
        message = "The model quota is used up for now. Try again shortly."
        raise ApiError(429, "model_rate_limited", message, {"Retry-After": "60"}) from exc
    except ProviderError as exc:
        raise ApiError(502, "model_unavailable", "The model service failed. Try again.") from exc

    events = answer_events(
        state.repo,
        state.generator,
        retrieval,
        session,
        body.question,
        state.settings.min_similarity,
        request.state.request_id,
        started,
    )
    return StreamingResponse(
        to_sse(events),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/cron/daily")
async def daily_cleanup(
    request: Request, authorization: Annotated[str, Header()] = ""
) -> CleanupOut:
    """Run once a day by Vercel. Its database query also keeps the free project awake."""
    secret = request.app.state.settings.cron_secret.get_secret_value()
    # With no secret configured, nobody can run it.
    if not secret or not secrets.compare_digest(
        authorization.encode(), f"Bearer {secret}".encode()
    ):
        raise ApiError(401, "unauthorized", "Not allowed.")

    state = request.app.state
    sessions, paths = await state.repo.expired_sessions(limits.CLEANUP_GRACE, limits.CLEANUP_BATCH)
    # Files first: the rows are the only record of what to delete. If this fails the rows
    # stay, and tomorrow's run tries again.
    try:
        await state.storage.delete(paths)
    except StorageError as exc:
        raise ApiError(502, "storage_unavailable", "File storage failed.") from exc
    deleted = await state.repo.delete_expired_sessions(sessions)
    return CleanupOut(deleted_sessions=deleted, deleted_files=len(paths))
