# CLAUDE.md

Guidance for Claude Code working in the `indexer/` module. See `../CLAUDE.md` for repo-wide context and `../.claude/skills/architecture/SKILL.md` for the full cross-module picture.

## What this module is

Vector index + retriever over crawler extractions, designed to let us A/B four things without rewriting the module: embedder, chunker, vector store, retrieval strategy. Each axis is a `Protocol` in `src/protocols.py`; concrete adapters live under `src/<axis>/`.

## Commands

```bash
uv sync
# Schema (from repo root):
psql -d knowbase -f ../db/schema.sql

uv run python main.py embed-pending --experiment baseline
uv run python main.py query "some text" --experiment baseline --k 5
uv run python main.py status
uv run python main.py promote --experiment baseline --yes

uv run pytest
```

## Architectural invariants — don't break these

1. **Four axes, four protocols.** If you're tempted to reach past the protocol (e.g. the retriever introspects the store's SQL), stop and add a protocol method instead. Keeping the abstractions honest is the whole point of the module.
2. **Experiments never touch `source_files.embedding_*`.** `src/pipeline.py` only writes to `embedding_runs` and the per-experiment vector table. The only code path that writes live columns is `src/cli/promote.py` → `DatabaseManager.promote_experiment`. If you find a new code path that writes live state, you have introduced a bug.
3. **Fast CLI commands do not import ML libraries.** `status` and `promote` must cold-start in well under a second. This means `embedders/sentence_transformer.py` (which imports `sentence_transformers`) is imported lazily inside `embedders/__init__.py::create()`. Do not hoist those imports to the top of `embedders/__init__.py` or to `src/__init__.py` (which stays empty).
4. **One vector table per experiment.** Different embedders have different dimensions; pgvector indexes are fixed-dim. The table is `embeddings_<experiment>` and the adapter creates it lazily on first `ensure_ready()`. Do not try to share a table across experiments.
5. **Re-running `embed-pending` for a book is idempotent.** The pipeline calls `store.delete_by_book(book_id)` before writing the new chunks — this is what makes it safe to re-run after changing a chunker config.

## Adding a new adapter

Four steps, regardless of axis:

1. Implement the protocol (see `src/protocols.py`) as a new file under `src/<axis>/`.
2. Add a branch to `src/<axis>/__init__.py::create()` mapping your `type` string to the constructor.
3. Add an experiment TOML that uses it (or update an existing one).
4. If your adapter needs new dependencies, add them to `pyproject.toml`.

If your adapter needs new storage (e.g. a different vector DB), the `ensure_ready(dim)` method is your hook — create collections/indexes there.

## Data flow

```
books + extractions          # read
        │
        ▼
Chunker.chunk(rows) ──► Chunk[]
        │
        ▼
Embedder.embed_documents(texts) ──► np.ndarray
        │
        ▼
VectorStore.upsert(EmbeddedChunk[])
        │
        └── embedding_runs row: pending → processing → processed/failed

Query time:
  Retriever.retrieve(query)
    ├── Embedder.embed_query(query) ──► vector
    └── VectorStore.search(vector, k, book_ids=…) ──► RetrievalResult[]
```

## Database

See `../db/schema.sql`. Indexer-owned tables: `embedding_runs`, per-experiment `embeddings_<name>` (created lazily). Indexer-owned columns on `source_files`: `embedding_status`, `live_experiment`, `embedded_at`, `embedding_error`, `last_embedding_error_at`. Do not write to any other table from this module.

## Tests

Tests live in `tests/`. Unit tests for the chunker exist (`test_one_per_extraction.py`); add unit-level coverage for new adapters in the same shape. Integration tests for the full embed-pending path need a running Postgres with pgvector and aren't wired up yet (waiting on a reproducible local DB fixture).
