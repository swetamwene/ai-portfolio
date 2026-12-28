"""The demo files and how they are loaded. The SQL itself is tested in test_postgres.py."""

import asyncio

from fakes import FakeEmbedder

from app import limits
from scripts.seed_demo import embed, read_demo_files


def test_every_demo_file_is_small_readable_and_labelled_as_invented():
    files = read_demo_files()
    assert len(files) == 3
    for file in files:
        assert 0 < len(file.chunks) <= limits.INGEST_BATCH
        assert "invented for the DocuMind demo" in file.chunks[0].text


def test_one_vector_per_passage():
    files = read_demo_files()
    vectors = asyncio.run(embed(FakeEmbedder(), files))
    assert [len(v) for v in vectors] == [len(f.chunks) for f in files]
