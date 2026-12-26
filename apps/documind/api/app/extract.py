"""Turn an uploaded file into a list of page texts."""

import io

from pypdf import PdfReader


class UnreadableDocument(Exception):
    """A problem with the file itself. The message is shown to the user."""


def extract_pages(data: bytes, mime: str, max_pages: int) -> list[str]:
    pages = _pdf_pages(data, max_pages) if mime == "application/pdf" else [_text(data)]
    pages = [_clean(page) for page in pages]
    if not any(page.strip() for page in pages):
        raise UnreadableDocument("No text found. Scanned PDFs are not supported.")
    return pages


def _pdf_pages(data: bytes, max_pages: int) -> list[str]:
    # The declared type and extension are only claims; check the content.
    if not data.startswith(b"%PDF-"):
        raise UnreadableDocument("This file is not a PDF.")
    try:
        reader = PdfReader(io.BytesIO(data))
        if len(reader.pages) > max_pages:
            raise UnreadableDocument(f"The PDF has more than {max_pages} pages.")
        return [page.extract_text() for page in reader.pages]
    except UnreadableDocument:
        raise
    except Exception as exc:  # pypdf raises many types on damaged or encrypted files
        raise UnreadableDocument("The PDF is damaged or password protected.") from exc


def _text(data: bytes) -> str:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise UnreadableDocument("Text files must be UTF-8.") from exc
    if "\x00" in text:
        raise UnreadableDocument("This looks like a binary file, not text.")
    return text


def _clean(text: str) -> str:
    # Postgres text cannot hold NUL characters or unpaired surrogates.
    return text.replace("\x00", "").encode("utf-8", "replace").decode("utf-8")
