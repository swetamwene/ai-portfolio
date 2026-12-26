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
    per_ip: int  # short burst limit ...
    ip_window: int  # ... over this many seconds
    per_ip_day: int  # one visitor's share of a day
    per_day: int | None  # all visitors together, to protect the free quota


# Placeholders until the real free-tier quotas are read from AI Studio.
RATES = {
    "ask": Rate(per_ip=10, ip_window=60, per_ip_day=30, per_day=200),
    # Calls only. The shared embedding quota is counted in chunks, below.
    "ingest": Rate(per_ip=30, ip_window=60, per_ip_day=100, per_day=None),
    "upload": Rate(per_ip=10, ip_window=3600, per_ip_day=15, per_day=100),
    "session": Rate(per_ip=10, ip_window=3600, per_ip_day=30, per_day=500),
}

# Chunks embedded per day. One ingest call embeds up to INGEST_BATCH of them.
CHUNKS_PER_IP_DAY = 400  # enough for one document of the maximum size, plus some
CHUNKS_PER_DAY = 2000

# The daily cleanup waits this long after expiry, so an upload URL issued just before a
# session expired (valid 2 hours) cannot add a file after its rows are gone.
CLEANUP_GRACE = timedelta(hours=2)
CLEANUP_BATCH = 500  # sessions per run, the most one day can create
