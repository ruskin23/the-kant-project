# Crawler

The PDF extraction module of **[The Kant Project](../README.md)**. Extracts heading-text pairs from PDF textbooks using TOC-driven semantic matching and stores them in PostgreSQL — feeding downstream modules (`indexer/` and `agent/`).

## Overview

Book Crawler extracts structured content from PDF textbooks by:

1. Extracting the Table of Contents (TOC) from the PDF
2. Using semantic similarity to locate each heading on its page
3. Computing content ranges based on heading hierarchy
4. Storing the structured data in PostgreSQL

The key insight is that TOC entries tell us *what* headings exist and *which pages* they're on. We then use sentence embeddings to find the exact line where each heading appears, handling variations between TOC text and actual heading text.

## Installation

Requires Python 3.11+ and [uv](https://github.com/astral-sh/uv).

```bash
# Install dependencies
uv sync
```

## Usage

The crawler is driven by a small CLI with four subcommands:

```bash
uv run python main.py scan              # walk crawler-data/, update the manifest
uv run python main.py process-pending   # process every pending source file
uv run python main.py status            # manifest counts by segmentation status
uv run python main.py process <pdf>     # process one PDF directly (manual override)
```

### Library workflow (recommended)

1. Drop PDFs into `crawler-data/` at the repo root (gitignored).
2. `python main.py scan` — every PDF is hashed (SHA-256), and a row is upserted into `source_files`. Re-runs are idempotent: same content → same row, regardless of file renames.
3. `python main.py process-pending` — every entry with `segmentation_status='pending'` is run through the extraction pipeline. Successful runs are linked to their `books.id` and marked `processed`; failures store the error and are marked `failed`.
4. `python main.py status` — see the breakdown.

Re-running `process-pending` is safe; it skips anything not in `pending`.

### Single-file mode

`python main.py process path/to/file.pdf` runs the pipeline directly without touching the manifest. Use this when working with a PDF outside `crawler-data/`.

Options for `process` and `process-pending`:
- `--max-depth N` — Maximum TOC depth to extract (default: 3)
- `--min-confidence N` — Minimum similarity threshold for heading matching (default: 0.6)
- `--log-level LEVEL` — Logging verbosity (DEBUG, INFO, WARNING, ERROR)
- `--data-dir PATH` (scan / process-pending only) — override the library directory

### View Results

Preview extraction results without using the database:

```bash
# TOC view - hierarchical list with line counts
uv run python scripts/view.py --preview textbook.pdf --mode toc

# Tree view - hierarchy with first/last lines of content
uv run python scripts/view.py --preview textbook.pdf --mode tree

# Summary - statistics only
uv run python scripts/view.py --preview textbook.pdf --mode summary
```

Query results from the database:

```bash
# Search by book title (partial match)
uv run python scripts/view.py --db "Foundations of Math" --mode toc
```

Export to JSON:

```bash
uv run python scripts/view.py --preview textbook.pdf --output results.json
uv run python scripts/view.py --db "book name" --output results.json
```

## How It Works

### 1. TOC Extraction

Uses PyMuPDF's `get_toc()` to extract the table of contents, which provides:
- Heading text
- Hierarchy level (1 = chapter, 2 = section, 3 = subsection)
- Page number

### 2. Page Text Extraction

Extracts raw text from each page along with positional information (Y-coordinates) for header/footer detection.

### 3. Header/Footer Detection

Identifies repeating patterns (chapter titles, page numbers) that appear in the same position across multiple pages. These are marked and excluded from content extraction.

### 4. Heading Location via Semantic Similarity

For each TOC entry:
1. Go to the indicated page
2. Get content lines (excluding headers/footers)
3. Normalize both heading and candidate lines (remove section numbers, lowercase)
4. Compute cosine similarity using sentence-transformers (`all-MiniLM-L6-v2`)
5. Select the line with highest similarity above the confidence threshold
6. If not found, try adjacent pages (TOC page numbers can be off by 1-2)

### 5. Content Range Computation

Uses **inclusive nesting**: a heading at level N includes all content until the next heading at level ≤ N.

Example:
```
Chapter 1 (level 1)      → content until next level 1
  Section 1.1 (level 2)  → content until next level 1 or 2
    1.1.1 (level 3)      → content until next level 1, 2, or 3
```

### 6. Content Extraction

Extracts raw text between heading boundaries, spanning multiple pages if needed. Header/footer lines are excluded.

## Configuration

Environment variables (prefix with `CRAWLER_`):

| Variable | Default | Description |
|----------|---------|-------------|
| `CRAWLER_DATABASE_URL` | `postgresql://localhost/knowbase` | PostgreSQL connection string |
| `CRAWLER_DATA_DIR` | `<repo-root>/crawler-data` | Library directory walked by `scan` |
| `CRAWLER_MAX_TOC_DEPTH` | `3` | Maximum heading depth to extract |
| `CRAWLER_MIN_HEADING_CONFIDENCE` | `0.6` | Similarity threshold for heading matching |
| `CRAWLER_EMBEDDING_MODEL` | `all-MiniLM-L6-v2` | Sentence transformer model |
| `CRAWLER_HEADER_ZONE_RATIO` | `0.08` | Top % of page considered header zone |
| `CRAWLER_FOOTER_ZONE_RATIO` | `0.10` | Bottom % of page considered footer zone |
| `CRAWLER_MIN_REPETITION_RATIO` | `0.5` | Fraction of pages a header/footer pattern must appear on to be detected |
| `CRAWLER_HEADER_FOOTER_SAMPLE_PAGES` | `20` | Number of pages sampled for header/footer detection |
| `CRAWLER_ADJACENT_PAGE_SEARCH` | `true` | Search ±1 page when a TOC heading isn't found on its declared page |
| `CRAWLER_LOG_LEVEL` | `INFO` | Default log level (overridable per-command with `--log-level`) |

Or create a `.env` file:

```env
CRAWLER_DATABASE_URL=postgresql://user:pass@localhost/knowbase
CRAWLER_MAX_TOC_DEPTH=3
```

## Database Schema

Schema lives at the repo root in `../db/schema.sql` (shared across modules). Crawler-owned tables:

- **`books`** — extracted book metadata (title, authors, total_pages, pdf_path).
- **`pages`** — raw page text per book.
- **`toc`** — table-of-contents entries with self-referential `parent_id` for hierarchy.
- **`extractions`** — final heading→content pairs with page/line ranges. This is the table downstream modules consume.
- **`source_files`** — the library manifest. Tracks every PDF in `crawler-data/`, identified by SHA-256 hash. The crawler writes the `segmentation_*` columns; the indexer writes the `embedding_*` columns on the same row.

Initialize the schema (from the repo root):

```bash
createdb knowbase
psql -d knowbase -f db/schema.sql    # requires pgvector extension
```

## Project Structure

```
crawler/
├── main.py              # CLI dispatcher — execs into src/cli/<cmd>.py
├── pyproject.toml       # Dependencies
├── scripts/
│   └── view.py          # View/export utility
├── tests/
│   └── test_pipeline_sample_book.py   # E2E smoke test on the sample book (no DB)
└── src/
    ├── config.py            # Settings + setup_logging
    ├── models.py            # Pydantic models (incl. SourceFile)
    ├── library.py           # Library scanning: hash, normalize, walk crawler-data/
    ├── pdf_reader.py        # PDF extraction (PyMuPDF)
    ├── text_processing.py   # Header/footer detection
    ├── heading_locator.py   # Semantic similarity matching (encoder injected)
    ├── embedder.py          # SentenceTransformer wrapper (heavy ML import isolated here)
    ├── content_extractor.py # Content range computation
    ├── database.py          # PostgreSQL operations (incl. manifest CRUD)
    ├── pipeline.py          # Orchestration
    ├── viewer.py            # Output formatting
    └── cli/
        ├── scan.py            # `crawler scan` — fast, no ML
        ├── status.py          # `crawler status` — fast, no ML
        ├── process.py         # `crawler process <pdf>` — loads ML
        └── process_pending.py # `crawler process-pending` — loads ML
```

## Tests

```bash
uv sync --extra dev          # once, to install pytest
uv run pytest
```

`tests/test_pipeline_sample_book.py` runs the full extraction pipeline (without touching the database) against the sample book in `crawler-data/foundations-of-mathematics.pdf` and checks the output shape. Takes ~10–15s the first time (loads the sentence-transformer model) and a few seconds thereafter.

## Dependencies

- **PyMuPDF** - PDF text and TOC extraction
- **sentence-transformers** - Semantic similarity for heading matching
- **psycopg** - PostgreSQL async driver
- **pydantic** - Data validation and settings
