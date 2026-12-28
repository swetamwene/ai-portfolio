"""What the app needs from the database. Postgres implements it; tests use a fake.

Every method that reads or writes a visitor's data takes their session hash and must
ignore expired sessions.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol
from uuid import UUID

from app.chunking import Chunk


class SessionExpired(Exception):
    pass


class DocumentLimitReached(Exception):
    pass


@dataclass(frozen=True)
class NewDocument:
    id: UUID
    name: str
    mime: str
    size_bytes: int
    storage_path: str


@dataclass(frozen=True)
class Document:
    id: UUID
    name: str
    status: str
    pages: int | None
    chunks_done: int
    chunks_total: int | None
    error: str | None
    is_demo: bool


@dataclass(frozen=True)
class Job:
    cursor: int
    name: str
    mime: str
    storage_path: str


@dataclass(frozen=True)
class Hit:
    chunk_id: int
    document: str
    page: int
    text: str
    similarity: float  # cosine similarity to the question


@dataclass(frozen=True)
class QueryRecord:
    question: str
    chunk_ids: list[int]
    refused: bool
    latency_ms: int
    tokens_in: int
    tokens_out: int
    cost_usd: float


class Repository(Protocol):
    async def create_session(self, session: str, ttl: timedelta) -> datetime: ...

    async def session_is_live(self, session: str) -> bool: ...

    async def create_document(self, session: str, document: NewDocument, limit: int) -> None: ...

    async def list_documents(self, session: str) -> list[Document]: ...

    async def get_document(self, session: str, document_id: UUID) -> Document | None: ...

    async def claim_job(
        self, session: str, document_id: UUID, lease: UUID, seconds: int
    ) -> Job | None:
        """Lease an unfinished job. None if there is nothing to claim."""
        ...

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
        """Store chunks and advance the cursor atomically. False if the lease was lost."""
        ...

    async def release_job(self, session: str, document_id: UUID, lease: UUID) -> None: ...

    async def fail_document(
        self, session: str, document_id: UUID, lease: UUID, error: str
    ) -> None: ...

    async def search_vector(
        self, session: str, embedding: list[float], demo: bool, limit: int
    ) -> list[Hit]:
        """Closest chunks in the visitor's ready documents, or in the demo corpus."""
        ...

    async def search_text(
        self, session: str, question: str, embedding: list[float], demo: bool, limit: int
    ) -> list[Hit]:
        """Full-text matches on any word of the question, best first."""
        ...

    async def record_query(self, session: str, record: QueryRecord) -> None: ...

    async def expired_sessions(self, grace: timedelta, limit: int) -> tuple[list[str], list[str]]:
        """Sessions expired longer than `grace`, and the storage paths of their files."""
        ...

    async def delete_expired_sessions(self, sessions: list[str]) -> int:
        """Delete those sessions and, by cascade, everything they own."""
        ...
