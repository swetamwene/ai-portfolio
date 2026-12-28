"""Load the demo documents from demo/. Lists them only, unless given --apply.

uv run --env-file ../../../.env python scripts/seed_demo.py [--apply]

They go through the same extraction, chunking and embedding as an upload. The old demo set
is replaced in one transaction, so visitors never see it half loaded.
"""

import asyncio
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

import httpx
import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import limits  # noqa: E402
from app.chunking import Chunk, chunk_pages  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.extract import extract_pages  # noqa: E402
from app.loop import loop_factory  # noqa: E402
from app.providers.base import Embedder  # noqa: E402
from app.providers.gemini import GeminiEmbedder  # noqa: E402

DEMO = Path(__file__).resolve().parent.parent / "demo"

# No session: the schema then requires is_demo, and no visitor can claim or change the row.
# The storage path only has to be unique. Nothing reads the file of a finished document.
INSERT_DOCUMENT = """
insert into documind.documents
    (id, session_hash, name, mime, size_bytes, storage_path, status, pages, is_demo)
values (%(id)s, null, %(name)s, %(mime)s, %(size)s, %(path)s, 'ready', %(pages)s, true)
"""

INSERT_JOB = """
insert into documind.jobs (document_id, cursor, total) values (%(id)s, %(total)s, %(total)s)
"""

INSERT_CHUNKS = """
insert into documind.chunks (document_id, ordinal, page, text, embedding)
select %(id)s, c.ordinal, c.page, c.text, c.embedding::extensions.vector
from unnest(
    %(ordinals)s::int[], %(chunk_pages)s::int[], %(texts)s::text[], %(embeddings)s::text[]
) as c (ordinal, page, text, embedding)
"""


@dataclass(frozen=True)
class DemoFile:
    name: str
    mime: str
    size: int
    pages: int
    chunks: list[Chunk]


def read_demo_files(folder: Path = DEMO) -> list[DemoFile]:
    files = []
    for path in sorted(folder.iterdir()):
        mime = limits.MIME_BY_EXTENSION[path.suffix.lower()]
        data = path.read_bytes()
        pages = extract_pages(data, mime, limits.MAX_PAGES)
        files.append(DemoFile(path.name, mime, len(data), len(pages), chunk_pages(pages)))
    return files


async def embed(embedder: Embedder, files: list[DemoFile]) -> list[list[list[float]]]:
    return [
        await embedder.embed_documents(file.name, [chunk.text for chunk in file.chunks])
        for file in files
    ]


def replace_demo(url: str, files: list[DemoFile], vectors: list[list[list[float]]]) -> None:
    with psycopg.connect(url, prepare_threshold=None) as db:  # commits only if all of it works
        db.execute("delete from documind.documents where is_demo")
        for file, embeddings in zip(files, vectors, strict=True):
            document_id = uuid4()
            values = {
                "id": document_id,
                "name": file.name,
                "mime": file.mime,
                "size": file.size,
                "path": f"demo/{document_id}",
                "pages": file.pages,
                "total": len(file.chunks),
                "ordinals": [chunk.ordinal for chunk in file.chunks],
                "chunk_pages": [chunk.page for chunk in file.chunks],
                "texts": [chunk.text for chunk in file.chunks],
                "embeddings": [
                    str(vector) for _, vector in zip(file.chunks, embeddings, strict=True)
                ],
            }
            db.execute(INSERT_DOCUMENT, values)
            db.execute(INSERT_JOB, values)
            db.execute(INSERT_CHUNKS, values)


async def main(apply: bool) -> None:
    files = read_demo_files()
    for file in files:
        print(f"{file.name}: {file.size} bytes, {len(file.chunks)} passages")
    if not apply:
        print("Nothing changed. Run with --apply to replace the demo documents.")
        return
    settings = get_settings()
    async with httpx.AsyncClient(timeout=30) as client:
        embedder = GeminiEmbedder(
            client,
            settings.gemini_api_key.get_secret_value(),
            settings.embedding_model,
            settings.embedding_dim,
            settings.embedding_batch_size,
        )
        vectors = await embed(embedder, files)
    replace_demo(os.environ["DATABASE_URL"], files, vectors)
    print("Demo documents replaced.")


if __name__ == "__main__":
    asyncio.run(main("--apply" in sys.argv[1:]), loop_factory=loop_factory())
