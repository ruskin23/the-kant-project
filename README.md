# The Kant Project

An open-source toolkit for turning textbooks into a searchable, queryable knowledge base.

## Modules

- **`crawler/`** — Extracts heading→content text segments from PDF textbooks into PostgreSQL. Uses the PDF's table of contents plus semantic similarity (sentence embeddings) to locate headings on their pages. Ships with a content-addressed library manifest (`source_files`, keyed by SHA-256) and a `scan` / `process-pending` workflow.
- **`indexer/`** — Vector indexer + retriever over crawler extractions. Experiment-first: four swappable adapter axes (embedder, chunker, vector store, retrieval strategy) composed via TOML experiment files. Experiments stay isolated; only explicit `promote` touches the live state. Ships with a `bge-small-en-v1.5 + one_per_extraction + pgvector + dense` baseline experiment; stubs are wired in for `openai` embedder, `fixed_window` chunker, and `mmr` / `hybrid` retrievers.
- **`agent/`** — Chat agent built on the indexer, using the OpenAI Agents SDK routed through OpenRouter (OpenAI-compatible). Exposes `search_knowbase` + `list_indexed_books` tools, streams responses, and persists conversation history in Postgres (`chat_sessions` / `chat_messages`).
- **`the-ui/`** — Local Electron dashboard, vanilla HTML/CSS/JS. Vector Reliquary II design system, hash routing, IPC-backed data layer. All five pages wired: Dashboard, Library, Viewer, Index, and Chat.

## Layout

```
the-kant-project/
├── crawler/         # Python — PDF extraction pipeline
├── indexer/         # Python — vector index + retriever (experiment-first)
├── agent/           # Python — chat agent over the indexer (OpenAI Agents SDK)
├── the-ui/          # Electron — local dashboard
├── crawler-data/    # gitignored — drop PDFs here for the crawler to process
└── db/              # shared Postgres schema
```

Each module has its own README with setup and usage details.

## Requirements

- PostgreSQL running locally with the `pgvector` extension available (single shared database across modules; default name `knowbase`).
- Apply the schema once from the repo root: `psql -d knowbase -f db/schema.sql`. Do this against a **fresh** database — `db/schema.sql` uses `CREATE TABLE IF NOT EXISTS`, which silently no-ops on tables that already exist with an outdated shape.
- Python 3.11+ and [uv](https://github.com/astral-sh/uv) for the Python modules.
- Node.js 20+ for `the-ui/`.

## Contributing

Contributions are welcome. See [`CONTRIBUTING.md`](CONTRIBUTING.md) for local setup, ground rules, and PR guidelines. Bug reports and feature requests go in [GitHub Issues](../../issues).
