import pytest
from fakes import make_pdf

from app.extract import UnreadableDocument, extract_pages

PDF = "application/pdf"


def test_pdf_pages_keep_their_order():
    pages = extract_pages(make_pdf(["first page", "", "third page"]), PDF, 50)
    assert [p.strip() for p in pages] == ["first page", "", "third page"]


def test_text_file_is_one_page_and_loses_its_bom():
    assert extract_pages("\ufeffhello".encode(), "text/plain", 50) == ["hello"]


@pytest.mark.parametrize(
    ("data", "mime", "message"),
    [
        (b"just text", PDF, "not a PDF"),
        (b"%PDF-1.4 broken", PDF, "damaged"),
        (make_pdf([""]), PDF, "No text"),
        (make_pdf(["a", "b", "c"]), PDF, "more than 2 pages"),
        (b"   \n ", "text/plain", "No text"),
        (b"\xff\xfe\x00a", "text/plain", "UTF-8"),
        (b"ab\x00cd", "text/markdown", "binary"),
    ],
    ids=["not-pdf", "damaged", "scanned", "too-long", "blank", "encoding", "binary"],
)
def test_bad_files_are_rejected_with_a_reason(data, mime, message):
    with pytest.raises(UnreadableDocument, match=message):
        extract_pages(data, mime, 2)
