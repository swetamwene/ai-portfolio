"""Upload and ingestion limits in one place."""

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
