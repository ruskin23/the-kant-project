# The Kant Project

An open-source toolkit for turning textbooks into a searchable, queryable knowledge base. Drop PDFs in, get back grounded chat with citations down to the section and page.

The pipeline is four small modules sharing a single Postgres + pgvector database — no message bus, no microservices, no cloud dependencies. Everything runs locally except the LLM call, which is routed through [OpenRouter](https://openrouter.ai/) so you can pick any model.

![Viewer — structured extractions beside the source PDF](docs/screenshots/viewer.png)

*The Viewer: every extraction is a heading→content unit with real page and line ranges, shown next to the page it came from. The screenshots throughout use two open-licensed math textbooks — Judson's* Abstract Algebra: Theory and Applications *and a* Foundations of Mathematics *text — so the examples are about group axioms rather than Kant, but any PDF textbook works.*

## Why

Most "chat with your PDF" tools throw the whole book at an embedder and call it done. That works for short documents and falls apart on textbooks, where structure (chapter → section → subsection) is the thing that makes retrieval useful. The Kant Project keeps that structure end-to-end:

- **The crawler** uses each PDF's table of contents to find heading boundaries semantically (sentence-transformer similarity against page text), then extracts heading→content pairs with page and line ranges. You get rows like *"Chapter 3 / Definitions and Examples / pp. 56–61"* instead of arbitrary 512-token windows.
- **The indexer** is experiment-first. Four swappable axes — embedder, chunker, vector store, retrieval strategy — compose into named *experiments*. Run as many as you like in parallel; only an explicit `promote` updates the live retrieval state.
- **The agent** uses the OpenAI Agents SDK with two tools (`search_knowbase`, `list_indexed_books`) and streams answers token-by-token. It reads the live experiment from the DB and queries that experiment's pgvector table directly — no Python imports between modules.
- **The UI** is a local Electron app with five pages (Dashboard, Library, Viewer, Search, Chat). Vanilla HTML/CSS/JS, no build step, no framework.

## Pipeline

```
crawler-data/*.pdf
   │  scan        → source_files manifest, keyed by SHA-256
   ▼
source_files (pending)
   │  process-pending  → TOC + semantic heading match
   ▼
extractions (heading, content, page_start/end, line_start/end)
   │  embed-pending --experiment baseline
   ▼
embeddings_baseline   (per-experiment pgvector table)
   │  promote --experiment baseline
   ▼
source_files.live_experiment = "baseline"
   │
   ▼
agent.search_knowbase(query)  →  cited passages  →  grounded chat
```

## The four modules

- **[`crawler/`](crawler/)** — PDF → structured extractions. Content-addressed manifest (`source_files`, keyed by SHA-256) means re-runs are idempotent regardless of file renames. `scan` / `process-pending` / `status` CLI.
- **[`indexer/`](indexer/)** — Vector indexer + retriever. Baseline experiment ships as `bge-small-en-v1.5 + one_per_extraction + pgvector + dense`. Stubs are wired in for an `openai` embedder, a `fixed_window` chunker, and `mmr` / `hybrid` retrievers — drop a new file under `src/<axis>/` and a TOML in `experiments/` to add an adapter, no core changes.
- **[`agent/`](agent/)** — Chat agent over the live indexer experiment. Built on the OpenAI Agents SDK, routed through OpenRouter so any model works. Conversation history persists in the shared Postgres via a custom `PostgresSession` (no separate SQLite file).
- **[`the-ui/`](the-ui/)** — Local Electron dashboard. The main process owns the Postgres pool and spawns the agent + indexer as Python subprocesses, talking to them over a JSONL IPC protocol. The renderer is vanilla HTML/CSS/JS — no React, no Vue, no build step.

## Screenshots

Dashboard — live state of the crawler → indexer → agent pipeline, read straight from the shared database (sources tracked, embed runs, chat sessions, module health):

![Dashboard](docs/screenshots/dashboard.png)

Search — dense retrieval over the live experiment, with the active recipe (embedder / chunker / store / retriever) on the left and scored results on the right. Click a result to open it in the Viewer:

![Search](docs/screenshots/search.png)

Chat — grounded conversation against the live experiment. Answers carry citations that link back into the Viewer, and sessions persist in Postgres:

![Chat](docs/screenshots/chat.png)

Library — every PDF the crawler has discovered, with page counts, extraction counts, and PDF-link status:

![Library](docs/screenshots/library.png)

## Requirements

- PostgreSQL with the `pgvector` extension. Single shared database across modules (default name `knowbase`).
  - Arch: `yay -S pgvector` (AUR)
  - Debian / Ubuntu: `apt install postgresql-<ver>-pgvector`
  - macOS: `brew install pgvector`
  - Docker: `pgvector/pgvector:pg16`
- Python 3.11+ and [uv](https://github.com/astral-sh/uv) for `crawler/`, `indexer/`, `agent/`.
- Node.js 20+ for `the-ui/`.
- An [OpenRouter](https://openrouter.ai/) API key for the chat agent. The agent makes paid API calls; pick a cheap model via `AGENT_MODEL` while you're poking around. (The crawler, indexer, and everything else are fully local.)

## Quickstart

```bash
# 1. Apply the shared schema (against a fresh database)
createdb knowbase
psql -d knowbase -c 'CREATE EXTENSION IF NOT EXISTS vector;'
psql -d knowbase -f db/schema.sql

# 2. Install module dependencies
( cd crawler && uv sync )
( cd indexer && uv sync )
( cd agent   && uv sync )
( cd the-ui  && npm install )

# 3. Drop a PDF in crawler-data/, then crawl + index + promote
( cd crawler  && uv run python main.py scan && uv run python main.py process-pending )
( cd indexer  && uv run python main.py embed-pending --experiment baseline \
              && uv run python main.py promote --experiment baseline --yes )

# 4. Chat with it
( cd agent && cp .env.example .env )    # add your OPENROUTER_API_KEY
( cd agent && uv run python main.py chat )

# Or open the dashboard
( cd the-ui && npm start )
```

See [`CONTRIBUTING.md`](CONTRIBUTING.md) for the full setup walkthrough including pgvector troubleshooting.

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

Each module has its own README with setup, configuration, and architecture notes.

## Design rules

A few invariants that keep the project small as it grows. Worth knowing if you're contributing:

- **One database, no module-private storage.** All four modules read and write through the same Postgres + pgvector instance. The shared schema lives at `db/schema.sql`.
- **No cross-module Python imports.** Modules talk through the database, not through `from indexer... import ...`. If shared code is needed, it gets promoted to a top-level package first.
- **Experiments never touch live state.** The only code path that updates `source_files.embedding_*` (the columns the agent reads) is `indexer promote`. Run as many experiments as you like; live retrieval doesn't move until you promote.
- **Fast CLI commands stay fast.** `crawler status`, `indexer status`, `indexer promote` cold-start in well under a second. Heavy ML imports (`sentence_transformers`, `torch`, the `agents` SDK) are isolated to the commands that actually need them.

## License

[MIT](LICENSE) © Ruskin Patel

## Contributing

Contributions are welcome. See [`CONTRIBUTING.md`](CONTRIBUTING.md) for local setup, ground rules, and PR guidelines. Bug reports and feature requests go in [GitHub Issues](../../issues). Security disclosures: see [`SECURITY.md`](SECURITY.md).
