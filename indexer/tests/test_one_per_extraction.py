"""Non-DB unit test for the baseline chunker."""

from src.chunkers.one_per_extraction import OnePerExtractionChunker


def _row(id: int, heading: str = "H", content: str = "c", **over):
    base = {
        "id": id,
        "book_id": 1,
        "heading": heading,
        "content": content,
        "level": 1,
        "page_start": 1,
        "page_end": 1,
        "line_start": 1,
        "line_end": 1,
    }
    base.update(over)
    return base


def test_chunk_per_extraction_basic():
    chunker = OnePerExtractionChunker()
    rows = [_row(1, "Intro", "The quick brown fox."), _row(2, "Chapter", "Another passage.")]
    out = list(chunker.chunk(rows))
    assert [c.extraction_id for c in out] == [1, 2]
    assert all(c.sub_index == 0 for c in out)
    assert all(c.text.startswith(c.heading) for c in out)


def test_chunk_drops_fully_blank():
    chunker = OnePerExtractionChunker(include_heading=False)
    rows = [_row(1, "H", ""), _row(2, "H", "something")]
    out = list(chunker.chunk(rows))
    assert [c.extraction_id for c in out] == [2]


def test_max_chars_truncates_content():
    chunker = OnePerExtractionChunker(max_chars=100, include_heading=False)
    rows = [_row(1, "H", "x" * 1000)]
    out = list(chunker.chunk(rows))
    assert len(out) == 1
    assert len(out[0].text) == 100
