# CLAUDE.md

Guidance for Claude Code working in the `crawler/` module of TheKantProject monorepo. See `../CLAUDE.md` for repo-wide context.

## Project Overview

The crawler is the PDF-extraction module of TheKantProject. It extracts structured content from PDF textbooks by matching table of contents entries to their actual locations using semantic similarity (sentence embeddings), producing heading-text pairs stored in PostgreSQL — consumed by `indexer/` and `agent/`.

## Commands

```bash
# Install dependencies
uv sync

# Initialize / migrate the database schema
psql -d knowbase -f ../db/schema.sql

# Library workflow (uses crawler-data/ at the repo root)
uv run python main.py scan                # walk crawler-data/, upsert manifest by SHA-256
uv run python main.py process-pending     # extract every pending source file
uv run python main.py status              # manifest counts by segmentation_status

# Manual single-file extraction (does not touch the manifest)
uv run python main.py process <pdf> [--max-depth 3] [--min-confidence 0.6]

# Preview / query helpers
uv run python scripts/view.py --preview <pdf> --mode tree|toc|summary
uv run python scripts/view.py --db "Book Title" --mode tree|toc|summary

# Tests (installs dev deps on first run)
uv sync --extra dev
uv run pytest
```

## Architecture

### 6-Stage Pipeline (`src/pipeline.py`)

1. **PDF Extraction** (`pdf_reader.py`) - PyMuPDF extracts TOC hierarchy and page text
2. **Page Processing** (`text_processing.py`) - Splits pages into lines with Y-position tracking
3. **Header/Footer Detection** (`text_processing.py`) - Detects repeating patterns to exclude from content
4. **Semantic Heading Location** (`heading_locator.py`) - Uses `all-MiniLM-L6-v2` embeddings to find exact line where each TOC heading appears via cosine similarity
5. **Content Range Computation** (`content_extractor.py`) - Determines content boundaries using inclusive nesting
6. **Storage** (`database.py`) - Async PostgreSQL operations via psycopg

### Inclusive Nesting Model

Headings include content until the next heading at the same or higher level:
- Chapter (L1) → includes content until next L1
- Section (L2) → includes content until next L1 or L2
- Subsection (L3) → includes content until next L1, L2, or L3

### Key Data Models (`src/models.py`)

- `TOCEntry` - Table of contents entry with level, title, page_number
- `HeadingLocation` - Located heading with confidence score and line position
- `Extraction` - Final heading-content pair with page/line boundaries
- `PageContent` / `LineInfo` - Page structure with header/footer detection

### Configuration (`src/config.py`)

Settings load from environment with `CRAWLER_` prefix:
- `DATABASE_URL` - PostgreSQL connection string
- `DATA_DIR` - library directory (default: `<repo-root>/crawler-data`)
- `EMBEDDING_MODEL` - Sentence transformer model name
- `MIN_HEADING_CONFIDENCE` - Similarity threshold (0-1, default 0.6)
- `HEADER_ZONE_RATIO` / `FOOTER_ZONE_RATIO` - Page zones for pattern detection

### Library (`src/library.py`)

Pure file-system helpers used by `main.py scan`:
- `compute_file_hash(path)` — streamed SHA-256 hex digest.
- `normalize_name(file_name)` — slugify (drop extension, hyphenate non-alphanumerics, lowercase).
- `iter_pdf_paths(data_dir)` — recursive sorted walk for `*.pdf`.
- `build_source_file(path, data_dir)` — assemble a `SourceFile` (with hash) from a discovered path.

Manifest persistence (upsert, mark-processing/processed/failed, summary) lives on `DatabaseManager` in `database.py`.

### CLI (`main.py` + `src/cli/`)

`main.py` is a stdlib-only dispatcher: it parses `argv[1]`, validates it against `{scan, process, process-pending, status}`, then `os.execvp`s into `src/cli/<cmd>.py`. The dispatcher imports nothing heavy.

Each `src/cli/*.py` module is a runnable script with eager top-level imports of only what it needs:
- `scan.py` and `status.py` — pydantic + psycopg only (~0.2s cold start).
- `process.py` and `process_pending.py` — also import `pipeline` (transitively `embedder`/torch, ~3.5s).

`src/embedder.py` is the only module that imports `sentence_transformers`. `src/__init__.py` is intentionally empty so importing any `src.*` submodule does not trigger the package-level eager import graph. **Do not add re-exports to `src/__init__.py`** — that's what previously caused fast commands to pay the ML import cost.

### Failure semantics

`ExtractionPipeline.process_pdf` wraps the DB writes after `insert_book` in a try/except: on failure it deletes the partial book (which cascades to any pages/toc/extractions already inserted) and re-raises. This keeps the `source_files` manifest and the `books` table from drifting out of sync — a `failed` manifest row should never be pointing at a half-ingested book.

### Tests

Tests live in `crawler/tests/`. `test_pipeline_sample_book.py` is the end-to-end smoke test: it runs `process_pdf_without_db` against `crawler-data/foundations-of-mathematics.pdf` and asserts on metadata, TOC depth, extraction hierarchy, and range validity. It loads the real sentence-transformer model (~10-15s per run) — keep it as the honest check that the full extraction path works. The DB path is not exercised here; a future integration test should spin up a throwaway Postgres database and run `process_pdf`.

## Database Schema

Schema lives at the repo root in `../db/schema.sql` (shared across modules). Crawler-owned tables:
- `books`, `pages`, `toc`, `extractions` — extracted content. The `toc` table supports hierarchy via `parent_id` self-reference.
- `source_files` — the library manifest. Identity is the SHA-256 `file_hash`; `path` is relative to `data_dir` and reflects the most recently observed location. Crawler owns the `segmentation_*` columns (`segmentation_status`, `segmentation_error`, `segmented_at`, `last_segmentation_error_at`). The indexer owns the `embedding_*` columns on the same table — do not write to those from here.

The manifest is independent of `books`: it tracks every PDF discovered in `crawler-data/`, including ones that haven't been processed or that failed.

## Debug Scripts

```bash
# Show lines on a page used for semantic matching
uv run python debug/show_page_lines.py <pdf> <page_number>

# With similarity scores against a specific heading
uv run python debug/show_page_lines.py <pdf> <page_number> --toc-heading "Heading Text"
```

Shows: all lines with y-positions, header/footer detection, normalized text, and similarity scores when `--toc-heading` is provided.
