# CLAUDE.md

Guidance for Claude Code working in TheKantProject monorepo. See `README.md` for the user-facing overview.

## Layout

| Path             | Purpose                                              | Tooling                  |
|------------------|------------------------------------------------------|--------------------------|
| `crawler/`       | PDF → Postgres extraction (TOC + embeddings)         | Python 3.11, uv          |
| `indexer/`       | Vector index + retriever, experiment-first           | Python 3.11, uv          |
| `db/`            | Shared Postgres schema (`db/schema.sql`)             | SQL, pgvector            |
| `crawler-data/`  | Gitignored. Source PDFs the crawler ingests          | —                        |
| `agent/`         | Chat agent over the indexer (Agents SDK + OpenRouter)| Python 3.11, uv          |
| `the-ui/`        | Local dashboard for inspecting/controlling modules   | Electron, vanilla JS     |

## Cross-module conventions

- **Shared Postgres database** across modules (default db name `knowbase`). Single source of truth is `db/schema.sql` at the repo root — crawler, indexer, and future modules all apply it with `psql -d knowbase -f db/schema.sql`. Requires the `pgvector` extension.
- Each module has its own `README.md` and (where relevant) `CLAUDE.md` — read those before making changes inside a module.
- Python modules use `uv` for dependency management.
- The UI is local-first Electron with vanilla HTML/CSS/JS in the renderer — no React/Vue/HTMX.

## Module status

- Crawler — `scan`, `process`, `process-pending`, `status` CLI over the `source_files` manifest.
- Indexer — four-axis adapter architecture (embedder/chunker/store/retriever). Baseline experiment is `bge-small-en-v1.5 + one_per_extraction + pgvector + dense`. Stubs exist for `openai` embedder, `fixed_window` chunker, `mmr` and `hybrid` retrievers — new adapters drop in without core changes (see `indexer/CLAUDE.md`).
- Agent — OpenAI Agents SDK routed through OpenRouter (OpenAI-compatible client) with `search_knowbase` + `list_indexed_books` tools; streams tokens, persists conversation via a custom `PostgresSession` writing to the shared `chat_sessions` / `chat_messages` tables. Reads `source_files.live_experiment` and queries that experiment's pgvector table directly — no Python imports from `indexer/`. See `agent/CLAUDE.md`.
- `the-ui` — Vector Reliquary II design system, app shell + hash router + state container + IPC-backed data layer. All five pages wired to real data: Dashboard (signals from DB), Library (real books), Viewer (real extractions/TOC/PDF via iframe), Index (indexer query-IPC subprocess), Chat (agent IPC subprocess, streaming tokens).

## Known gotchas

- **`createdb knowbase` against a pre-existing database is a silent trap.** `CREATE TABLE IF NOT EXISTS` in `db/schema.sql` will no-op on tables whose old definition lacks the new columns (we hit this once with `source_files`: the old crawler-era table existed, so the indexer's `embedding_*` columns were never added). If a fresh schema apply doesn't produce the expected columns, check `\d source_files` — you likely need explicit `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` to patch. For greenfield setups this doesn't happen.
- **On Arch Linux, `pgvector` is in AUR, not the official repos.** Install with `yay -S pgvector` (or `paru -S pgvector`), then restart `postgresql` so the extension is loadable.
- **Collation drift** (`database "X" has a collation version mismatch`) appears after a glibc update. Harmless for our use but blocks `createdb` until you run `ALTER DATABASE template1 REFRESH COLLATION VERSION;` (and the same for `postgres`).
