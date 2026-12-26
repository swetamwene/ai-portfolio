"""Upload and ingestion limits in one place."""

from dataclasses import dataclass
from datetime import timedelta

MAX_FILE_BYTES = 4 * 1024 * 1024
MAX_PAGES = 50
# Caps embedding quota per document: a 4 MB text file would otherwise make thousands.
MAX_CHUNKS = 300
MAX_DOCUMENTS_PER_SESSION = 3
INGEST_BATCH = 40  # chunks embedded and saved per ingest call
SESSION_TTL = timedelta(hours=24)
# Longer than maxDuration in vercel.json (60 s; Hobby would otherwise allow 300 s),
# so a live request never loses its lease.
LEASE_SECONDS = 120

BUCKET = "documind-uploads"
# The type comes from the extension: browsers often send none for .md files.
MIME_BY_EXTENSION = {".pdf": "application/pdf", ".txt": "text/plain", ".md": "text/markdown"}

MAX_QUESTION_CHARS = 500
RETRIEVE_PER_SEARCH = 20  # from vector search and from full-text search
TOP_PASSAGES = 5  # sent to the model after fusion
MAX_OUTPUT_TOKENS = 2048  # includes any thinking tokens


@dataclass(frozen=True)
class Rate:
    per_ip: int
    ip_window: int  # seconds
    per_day: int  # all visitors together, to protect the free quota


# Placeholders until the real free-tier quotas are read from AI Studio.
RATES = {
    "ask": Rate(per_ip=10, ip_window=60, per_day=200),
    "ingest": Rate(per_ip=30, ip_window=60, per_day=300),  # up to 8 calls per document
    "upload": Rate(per_ip=10, ip_window=3600, per_day=100),
    "session": Rate(per_ip=10, ip_window=3600, per_day=500),
}
