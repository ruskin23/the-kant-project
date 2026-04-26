# Indexer

The vector-index and retriever module of **[The Kant Project](../README.md)**. Turns `extractions` from the crawler into embeddings, stores them in Postgres via `pgvector`, and serves top-k retrieval to downstream consumers (the chat `agent/`, or ad-hoc `indexer query …`).

Designed as an **experimentation surface**: four swappable axes composed into named *experiments*. The point is to A/B different embedders, chunkers, vector stores and retrieval strategies without rewriting the module — and without disturbing whatever's currently serving live retrieval. Run as many experiments as you like; only an explicit `promote` updates the live state that the agent reads.

## Four axes

| Axis | What it picks | Production adapter | Stubs |
|------|---------------|--------------------|-------|
| **Embedder** | Turns text into vectors | `sentence_transformer` (MiniLM, bge, e5, …) | `openai` |
| **Chunker** | How extractions become embeddable units | `one_per_extraction` (one vector per extraction row) | `fixed_window` |
| **Vector store** | Where the vectors live + how search runs | `pgvector` (one table per experiment) | — |
| **Retriever** | Strategy applied to a query | `dense` | `mmr`, `hybrid` |

Each axis is a Python `Protocol` (`src/protocols.py`). Adding a new adapter = implement the protocol, drop a file in the matching `src/<axis>/` directory, add it to the registry in that package's `__init__.py`, and point an experiment at its `type`. No core changes.

> **Note.** Stubs are wired into the registry so experiment TOMLs can reference them, but they raise `NotImplementedError` at runtime. Only the production adapters in the table above are usable today; the stubs mark where a contributor can drop in real implementations.

## Experiments

An experiment is a declarative TOML file under `experiments/`:

```toml
# experiments/baseline.toml
name = "baseline"

[embedder]
type = "sentence_transformer"
model = "BAAI/bge-small-en-v1.5"

[chunker]
type = "one_per_extraction"

[store]
type = "pgvector"

[retriever]
type = "dense"
k = 10
```

Everything the indexer does is scoped to an experiment: `embed-pending --experiment baseline` only writes to `embeddings_baseline` and `embedding_runs` rows where `experiment='baseline'`. Experiments do not interfere with each other.

## Experiment vs. live

Two concerns, tracked separately:

- **Experiments** → `embedding_runs(experiment, book_id, status, …)`. Side-effect-free; run as many as you want.
- **Live retrieval** → `source_files.embedding_status`, `source_files.live_experiment`. One experiment at a time is promoted. The agent and any downstream consumer only look at `source_files.embedding_*` to decide what's queryable.

Only one CLI path updates `source_files.embedding_*`: `indexer promote --experiment <name> --yes`.

## Requirements

- Python 3.11+ and [uv](https://github.com/astral-sh/uv)
- PostgreSQL with the `pgvector` extension
- Shared schema applied from the repo root: `psql -d knowbase -f db/schema.sql`
- The crawler has already produced extractions for at least one book

## Usage

```bash
# Install
uv sync

# Run an experiment: chunk + embed every book without a processed run.
uv run python main.py embed-pending --experiment baseline

# Query it.
uv run python main.py query "what is a function?" --experiment baseline --k 5

# See how many books have been embedded under each experiment, and what's live.
uv run python main.py status

# Promote an experiment to live. This is the only way the agent sees results.
uv run python main.py promote --experiment baseline --yes

# IPC daemon mode (used by the-ui — JSONL stdin/stdout).
uv run python main.py query-ipc
```

## Configuration

Environment variables (prefix with `INDEXER_`):

| Variable | Default | Description |
|----------|---------|-------------|
| `DATABASE_URL` | `postgresql://localhost/knowbase` | PostgreSQL connection string |
| `EXPERIMENTS_DIR` | `<indexer>/experiments` | Where to look for experiment TOML files |
| `ACTIVE_EXPERIMENT` | `baseline` | Default experiment when `--experiment` is omitted |

## Project Structure

```
indexer/
├── main.py                   # CLI dispatcher
├── pyproject.toml
├── experiments/
│   └── baseline.toml         # one file per experiment
└── src/
    ├── __init__.py           # empty on purpose
    ├── config.py             # Settings + experiment loader
    ├── models.py             # Chunk, EmbeddedChunk, RetrievalResult, ExperimentConfig
    ├── protocols.py          # the four Protocols
    ├── registry.py           # type→factory across all axes
    ├── database.py           # embedding_runs + extractions reads + promote
    ├── pipeline.py           # orchestrates embed-pending
    ├── embedders/            # sentence_transformer + openai (stub)
    ├── chunkers/             # one_per_extraction + fixed_window (stub)
    ├── stores/               # pgvector
    ├── retrievers/           # dense + mmr (stub) + hybrid (stub)
    └── cli/                  # embed_pending, query, status, promote
```

## Database

Tables the indexer writes (see `../db/schema.sql`):

- **`embedding_runs`** — per-experiment, per-book processing record. Written by every experiment run.
- **`embeddings_<experiment>`** — per-experiment vector tables, created lazily by the `pgvector` store adapter on first upsert. Dimension depends on the chosen embedder, so these are not statically declared in `schema.sql`.
- **`source_files.embedding_*`** — live columns. Updated only by `promote`.
