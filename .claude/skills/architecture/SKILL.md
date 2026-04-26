---
name: architecture
description: Cross-module architecture for TheKantProject monorepo — module boundaries, shared database conventions, data flow from crawler → indexer → agent, and rules for adding new modules. Use when touching more than one module, adding a new module, changing the shared schema, or designing a feature that spans the pipeline.
---

# TheKantProject Architecture

One monorepo, one shared Postgres database (`knowbase`), several independent modules that pass data through the database — not through in-process calls or a message bus.

## Module boundaries

| Module | Role | Reads from | Writes to |
|--------|------|-----------|-----------|
| `crawler/` | PDF → structured text segments | `crawler-data/` (filesystem) | `books`, `pages`, `toc`, `extractions`, `source_files.segmentation_*` |
| `indexer/` | Vector index + retriever over extractions, experiment-first | `extractions`, `books` | `embedding_runs` (per-experiment), per-experiment `embeddings_<name>` vector tables, `source_files.embedding_*` (live only) |
| `agent/` | Chat agent over the live indexer experiment | `source_files.live_experiment`, `embeddings_<live>` table, `extractions`, `books` | `chat_sessions`, `chat_messages` |
| `the-ui/` | Local Electron dashboard | any module's DB state via main-process IPC | nothing (read-only renderer over the shared DB) |

**Rule:** modules communicate via the database, never by importing each other's Python packages. `indexer/` is allowed to read crawler tables; it is **not** allowed to `from crawler.src import ...`. If shared Python code becomes necessary, promote it to a top-level package before adding the import.

## Shared database

- Single DB, default name `knowbase`. Connection string lives in each module's own config as `<MODULE>_DATABASE_URL` (e.g. `CRAWLER_DATABASE_URL`, `INDEXER_DATABASE_URL`).
- Schema lives at the repo root in `db/schema.sql`. Every module reads from and applies this one file; no per-module migrations. Requires the `pgvector` extension.
- Use `psycopg` (v3, async) in Python modules. Keep DB code in a single `database.py` per module — do not scatter queries across files.

### Stage-prefixed status on `source_files` — for the *live* lifecycle only

`source_files` tracks, for each PDF, the state of the **one** canonical pipeline serving live retrieval. Stage prefixes namespace columns per module:

```
segmentation_*   (crawler owns)    — has this PDF been segmented?
embedding_*      (indexer owns)    — is this PDF embedded under the live experiment?
```

Each module writes only its own stage columns. The indexer's live columns (`embedding_status`, `live_experiment`, `embedded_at`, `embedding_error`) are updated **only** by the explicit `promote` step — never as a side-effect of an experimental embed run.

Status vocabulary: `pending | processing | processed | failed | skipped`. Consistent across stages.

### Experiments are first-class, separate from live state

The indexer is an experimentation surface: four swappable axes (embedder, chunker, vector store, retriever) combined into named *experiments*. Experiment runs are tracked in a dedicated table, not on `source_files`:

```
embedding_runs(experiment, book_id, status, embedder, chunker, store, chunk_count, started_at, finished_at, error)
PRIMARY KEY (experiment, book_id)
```

One experiment can be *promoted* to live via `indexer promote --experiment <name>`; promotion copies the experiment's per-book success state into `source_files.embedding_*` and sets `live_experiment = <name>`. This is the only code path that writes to `source_files.embedding_*`.

Per-experiment vector tables (`embeddings_<experiment>`) are created lazily by the pgvector store adapter, because dimensions depend on the chosen embedder and can't be known in the static schema.

## Data flow: end-to-end

```
crawler-data/*.pdf
   │  scan (hash → source_files row, segmentation_status='pending')
   ▼
source_files (manifest)
   │  process-pending (pipeline on each pending row)
   ▼
books ── toc (hierarchy)
   │
   └── extractions  ← the handoff surface for downstream modules
          │  indexer: embed each extraction row
          ▼
       embeddings_<experiment> (per-experiment pgvector tables)
          │  retriever: top-k over the live experiment's table
          ▼
       agent: grounded chat (search_knowbase + list_indexed_books tools)
```

The **handoff table between crawler and indexer is `extractions`**. Treat its columns (`book_id`, `heading`, `content`, `level`, `page_start/end`, `line_start/end`) as a public-ish interface — changes there ripple to the indexer.

## CLI patterns

Every Python module follows the pattern established by the crawler:

1. **Thin `main.py` dispatcher** — stdlib only, parses `argv[1]`, `os.execvp`s into `src/cli/<cmd>.py`. Imports nothing heavy.
2. **Per-command modules under `src/cli/`** — each one is a runnable script with eager top-level imports of *only what it needs*. Fast commands (status, scan) must not import ML libraries.
3. **Isolated heavy imports** — anything pulling in `torch`, `sentence_transformers`, or similar belongs in a single dedicated module (e.g. `src/embedder.py`). `src/__init__.py` stays empty. **Never add re-exports to `src/__init__.py`.**

Cold-start targets: fast commands ≤ 0.5s, ML-loading commands ~3–5s.

## Adding a new module

1. Create `<module>/` with its own `README.md`, `CLAUDE.md`, `pyproject.toml` (Python) or `package.json` (Node).
2. Config via pydantic settings with prefix `<MODULE>_` (e.g. `INDEXER_DATABASE_URL`).
3. Reuse the shared DB; add any new tables to the root `db/schema.sql`. Own only your stage's columns on shared tables like `source_files`.
4. Follow the `main.py` + `src/cli/` dispatcher pattern.
5. Update root `README.md` and `CLAUDE.md` module tables.

## What lives where

- Repo-wide docs: `README.md`, `CLAUDE.md` (both at repo root).
- Module docs: `<module>/README.md` (user-facing), `<module>/CLAUDE.md` (agent guidance).
- Sample data: `crawler-data/` (gitignored; contains `foundations-of-mathematics.pdf` for local testing).
- Debug scripts: `<module>/debug/` — ad-hoc inspection tools, not shipped as part of the CLI surface.
