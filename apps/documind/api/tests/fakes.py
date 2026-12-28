"""In-memory stand-ins for Postgres, Storage and Gemini, plus a tiny PDF builder.

The fake repository follows the Repository rules so the app can be tested offline. The
real SQL is tested in test_postgres.py.
"""

from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID

from app.providers.base import Usage
from app.rate_limit import CounterError
from app.repository import Document, DocumentLimitReached, Hit, Job, SessionExpired
from app.storage import ObjectNotFound, ObjectTooLarge, StorageError


class FakeRepository:
    def __init__(self):
        self.sessions = {}  # hash -> expires_at
        self.docs = {}  # id -> dict
        self.chunks = {}  # id -> list of (chunk, vector)
        self.vector_hits: list[Hit] = []  # what the searches return
        self.text_hits: list[Hit] = []
        self.searches = []
        self.queries = []

    def _live(self, session):
        return session in self.sessions and self.sessions[session] > datetime.now(UTC)

    def expire_all(self):
        self.sessions = {s: datetime(2000, 1, 1, tzinfo=UTC) for s in self.sessions}

    def _own(self, session, document_id):
        doc = self.docs.get(document_id)
        return doc if self._live(session) and doc and doc["session"] == session else None

    async def create_session(self, session, ttl):
        self.sessions[session] = datetime.now(UTC) + ttl
        return self.sessions[session]

    async def session_is_live(self, session):
        return self._live(session)

    async def create_document(self, session, document, limit):
        if not self._live(session):
            raise SessionExpired
        active = [
            d
            for d in self.docs.values()
            if d["session"] == session and d["view"].status != "failed"
        ]
        if len(active) >= limit:
            raise DocumentLimitReached
        view = Document(document.id, document.name, "pending", None, 0, None, None, False)
        self.docs[document.id] = {"session": session, "new": document, "view": view, "lease": None}
        self.chunks[document.id] = []

    async def list_documents(self, session):
        return [d["view"] for i, d in self.docs.items() if self._own(session, i)]

    async def get_document(self, session, document_id: UUID):
        doc = self._own(session, document_id)
        return doc["view"] if doc else None

    async def claim_job(self, session, document_id, lease, seconds):
        doc = self._own(session, document_id)
        if not doc or doc["lease"] or doc["view"].status not in ("pending", "processing"):
            return None
        doc["lease"] = lease
        new = doc["new"]
        return Job(doc["view"].chunks_done, new.name, new.mime, new.storage_path)

    async def save_batch(self, session, document_id, lease, cursor, chunks, vectors, total, pages):
        doc = self._own(session, document_id)
        if not doc or doc["lease"] != lease or doc["view"].chunks_done != cursor:
            return False
        self.chunks[document_id] += list(zip(chunks, vectors, strict=True))
        done = cursor + len(chunks)
        status = "ready" if done >= total else "processing"
        doc["view"] = replace(
            doc["view"], status=status, pages=pages, chunks_done=done, chunks_total=total
        )
        doc["lease"] = None
        return True

    async def release_job(self, session, document_id, lease):
        doc = self._own(session, document_id)
        if doc and doc["lease"] == lease:
            doc["lease"] = None

    async def fail_document(self, session, document_id, lease, error):
        doc = self._own(session, document_id)
        if doc and doc["lease"] == lease:
            doc["view"] = replace(doc["view"], status="failed", error=error)
            doc["lease"] = None

    async def search_vector(self, session, embedding, demo, limit):
        self.searches.append(("vector", session, demo))
        return self.vector_hits[:limit] if self._live(session) else []

    async def search_text(self, session, question, embedding, demo, limit):
        self.searches.append(("text", session, demo))
        return self.text_hits[:limit] if self._live(session) else []

    async def record_query(self, session, record):
        if self._live(session):
            self.queries.append(record)

    async def expired_sessions(self, grace, limit):
        cutoff = datetime.now(UTC) - grace
        sessions = [s for s, expires in self.sessions.items() if expires < cutoff][:limit]
        paths = [d["new"].storage_path for d in self.docs.values() if d["session"] in sessions]
        return sessions, paths

    async def delete_expired_sessions(self, sessions):
        gone = [s for s in sessions if s in self.sessions and not self._live(s)]
        for session in gone:
            del self.sessions[session]
        self.docs = {i: d for i, d in self.docs.items() if d["session"] not in gone}
        return len(gone)


class FakeCounter:
    def __init__(self):
        self.counts = {}
        self.broken = False

    async def increment(self, key, ttl, amount=1):
        if self.broken:
            raise CounterError("down")
        self.counts[key] = self.counts.get(key, 0) + amount
        return self.counts[key]


class FakeGenerator:
    def __init__(self):
        self.pieces = ["The kettle ", "boils fast [P1]."]
        self.error = None
        self.prompts = []

    async def stream(self, system, prompt):
        self.prompts.append((system, prompt))
        for piece in self.pieces:
            yield piece
        if self.error:
            raise self.error
        yield Usage(100, 20)


class FakeStorage:
    def __init__(self):
        self.objects = {}  # path -> bytes
        self.broken = False

    async def create_upload_url(self, path):
        return f"https://storage.example/{path}?token=t"

    async def download(self, path, max_bytes):
        if path not in self.objects:
            raise ObjectNotFound(path)
        if len(self.objects[path]) > max_bytes:
            raise ObjectTooLarge(path)
        return self.objects[path]

    async def delete(self, paths):
        if self.broken:
            raise StorageError("down")
        for path in paths:
            self.objects.pop(path, None)


class FakeEmbedder:
    def __init__(self):
        self.calls = []  # number of texts per call
        self.error = None

    async def embed_documents(self, title, texts):
        if self.error:
            raise self.error
        self.calls.append(len(texts))
        return [[0.0, 1.0] for _ in texts]

    async def embed_query(self, question):
        return [0.0, 1.0]


def make_pdf(pages: list[str]) -> bytes:
    """A minimal valid PDF with one line of text per page."""
    count = len(pages)
    kids = " ".join(f"{4 + i * 2} 0 R" for i in range(count))
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{kids}] /Count {count} >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    for i, text in enumerate(pages):
        stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET" if text else ""
        objects.append(
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {5 + i * 2} 0 R >>"
        )
        objects.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")

    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n{body}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(f"{offset:010d} 00000 n \n" for offset in offsets).encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n".encode()
    out += f"startxref\n{xref}\n%%EOF".encode()
    return bytes(out)
