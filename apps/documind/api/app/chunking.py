"""Split page text into overlapping chunks that never cross a page.

Keeping a chunk on one page means every citation has one exact page number. The cost is
that a sentence running over a page break is split between two chunks.
"""

from dataclasses import dataclass

CHUNK_SIZE = 1200  # characters
OVERLAP = 200
# Preferred places to cut, best first.
BREAKS = ("\n\n", ". ", "\n", " ")


@dataclass(frozen=True)
class Chunk:
    ordinal: int  # position within the document, starting at 0
    page: int  # starting at 1
    text: str


def chunk_pages(pages: list[str], size: int = CHUNK_SIZE, overlap: int = OVERLAP) -> list[Chunk]:
    """`pages[0]` is page 1. Blank pages produce no chunks."""
    # A cut is at least size // 2 past the start, so this guarantees forward progress.
    if not 0 <= overlap < size // 2:
        raise ValueError("overlap must be at least 0 and less than half of size")
    chunks: list[Chunk] = []
    for page_number, page_text in enumerate(pages, start=1):
        for text in _split(page_text.strip(), size, overlap):
            chunks.append(Chunk(ordinal=len(chunks), page=page_number, text=text))
    return chunks


def _split(text: str, size: int, overlap: int) -> list[str]:
    pieces: list[str] = []
    start = 0
    while len(text) - start > size:
        end = _cut_point(text, start, size)
        pieces.append(text[start:end].strip())
        start = _word_start(text, end - overlap, end)
    pieces.append(text[start:].strip())
    return [piece for piece in pieces if piece]


def _cut_point(text: str, start: int, size: int) -> int:
    """End of the chunk: the best break in the second half of the window."""
    for separator in BREAKS:
        found = text.rfind(separator, start + size // 2, start + size)
        if found != -1:
            return found + len(separator)
    return start + size  # one unbroken run of characters: hard cut


def _word_start(text: str, position: int, limit: int) -> int:
    """Move forward so the overlap does not begin in the middle of a word."""
    for index in range(position, limit):
        if index > 0 and text[index - 1].isspace():
            return index
    return position
