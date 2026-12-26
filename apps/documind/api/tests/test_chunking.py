import pytest

from app.chunking import chunk_pages


def numbered_words(count: int) -> str:
    return " ".join(f"word{i}" for i in range(count))


def test_short_page_is_one_chunk():
    [chunk] = chunk_pages(["  Hello world.  "])
    assert (chunk.ordinal, chunk.page, chunk.text) == (0, 1, "Hello world.")


def test_blank_pages_are_skipped_but_page_numbers_are_kept():
    chunks = chunk_pages(["", "second", "   \n ", "fourth"])
    assert [(c.ordinal, c.page, c.text) for c in chunks] == [(0, 2, "second"), (1, 4, "fourth")]


def test_long_page_respects_size_and_keeps_every_word_whole():
    text = numbered_words(1000)
    chunks = chunk_pages([text], size=200, overlap=40)
    assert len(chunks) > 1
    assert all(len(c.text) <= 200 for c in chunks)
    words = set(text.split())
    seen = {word for c in chunks for word in c.text.split()}
    assert seen == words  # nothing lost and no half words


def test_neighbouring_chunks_overlap():
    chunks = chunk_pages([numbered_words(200)], size=200, overlap=40)
    for left, right in zip(chunks, chunks[1:], strict=False):
        assert right.text.split()[0] in left.text.split()


def test_chunks_never_cross_a_page():
    chunks = chunk_pages(["alpha " * 100, "beta " * 100], size=120, overlap=20)
    for chunk in chunks:
        assert set(chunk.text.split()) == {"alpha" if chunk.page == 1 else "beta"}
    assert [c.ordinal for c in chunks] == list(range(len(chunks)))


def test_prefers_a_paragraph_break():
    first, second = "a" * 70, "b" * 70
    chunks = chunk_pages([f"{first}\n\n{second}"], size=100, overlap=0)
    assert [c.text for c in chunks] == [first, second]


def test_text_without_spaces_is_hard_cut():
    chunks = chunk_pages(["x" * 250], size=100, overlap=10)
    assert all(len(c.text) <= 100 for c in chunks)
    assert sum(len(c.text) for c in chunks) >= 250


@pytest.mark.parametrize("overlap", [-1, 50, 100])
def test_rejects_overlap_that_could_stall(overlap):
    with pytest.raises(ValueError):
        chunk_pages(["text"], size=100, overlap=overlap)
