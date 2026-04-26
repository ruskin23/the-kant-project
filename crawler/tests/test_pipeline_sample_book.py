"""End-to-end pipeline smoke test against the real sample book.

Runs the non-DB pipeline path on crawler-data/foundations-of-mathematics.pdf
and asserts the shape of the output. Loads the real sentence-transformer model,
so this test is slow (~5-10s) but it's the honest check that the full extraction
path still works after any change.
"""

from pathlib import Path

import pytest

from src.pipeline import ExtractionPipeline, PipelineConfig

SAMPLE_PDF = (
    Path(__file__).resolve().parent.parent.parent
    / "crawler-data"
    / "foundations-of-mathematics.pdf"
)


@pytest.fixture(scope="module")
def sample_extraction():
    if not SAMPLE_PDF.is_file():
        pytest.skip(f"sample PDF missing: {SAMPLE_PDF}")
    pipeline = ExtractionPipeline(PipelineConfig())
    return pipeline.process_pdf_without_db(SAMPLE_PDF)


def test_metadata_extracted(sample_extraction):
    metadata, _, pages, _ = sample_extraction
    assert metadata.title
    assert metadata.num_pages > 0
    assert len(pages.pages) == metadata.num_pages


def test_toc_respects_max_depth(sample_extraction):
    _, toc, _, _ = sample_extraction
    assert toc.entries, "TOC should not be empty"
    assert max(e.level for e in toc.entries) <= PipelineConfig().max_depth


def test_extractions_produced_with_hierarchy(sample_extraction):
    _, _, _, extractions = sample_extraction
    assert len(extractions) > 0
    levels = {e.level for e in extractions}
    # Sample book is known to have all three levels populated.
    assert levels == {1, 2, 3}


def test_extractions_have_valid_ranges(sample_extraction):
    _, _, pages, extractions = sample_extraction
    max_page = len(pages.pages)
    for ext in extractions:
        assert ext.heading
        assert 1 <= ext.page_start <= ext.page_end <= max_page
        assert ext.line_start >= 1
        assert ext.line_end >= 1
        # line_end only has to be >= line_start when the range is within a single page;
        # otherwise line_end refers to a later page and the ordering across pages matters, not within.
        if ext.page_start == ext.page_end:
            assert ext.line_end >= ext.line_start
