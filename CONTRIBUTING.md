# Contributing to The Kant Project

Thanks for considering a contribution. The project is small, opinionated, and
in active development — read this first so we're on the same page.

## Ground rules

- **One Postgres database.** All modules share `db/schema.sql`. Don't add a
  module-private database. If your change needs a new table, add it to the
  shared schema and document which module owns the writes.
- **No cross-module Python imports.** The crawler, indexer, and agent only
  share state through the database. If you find yourself wanting
  `from indexer... import ...` from inside `agent/`, stop and lift the shared
  code into a top-level package first.
- **Experiment-first, in the indexer.** New embedders, chunkers, vector
  stores, or retrieval strategies are added as adapters under `indexer/src/<axis>/`
  and selected via experiment TOML. Don't bolt new modes onto the live path.
  The only code that updates `source_files.embedding_*` is `indexer promote`.
- **Fast CLI commands stay fast.** `crawler status` / `indexer status` /
  `indexer promote` must cold-start in well under a second. Don't hoist
  `sentence_transformers`, `torch`, or the `agents` SDK into top-level
  imports of those code paths. See each module's `CLAUDE.md` for details.

## Local setup

### 0. Install `pgvector`

The shared schema requires the `pgvector` extension. Install it before running
`createdb`:

| OS | Command |
|----|---------|
| Arch | `yay -S pgvector` (it's in AUR, not the official repos) — restart `postgresql` after install |
| Debian / Ubuntu | `sudo apt install postgresql-<version>-pgvector` |
| macOS (Homebrew) | `brew install pgvector` |
| Docker | use the `pgvector/pgvector:pg16` image |

If `psql -d knowbase -c 'CREATE EXTENSION vector'` fails with *"extension
'vector' is not available"*, the package isn't installed (or Postgres needs a
restart to see it).

### 1. Database

```bash
createdb knowbase
psql -d knowbase -c 'CREATE EXTENSION IF NOT EXISTS vector;'
psql -d knowbase -f db/schema.sql
```

### 2. Python modules

```bash
cd crawler && uv sync && cd ..
cd indexer && uv sync && cd ..
cd agent   && uv sync && cd ..
```

### 3. UI

```bash
cd the-ui && npm install && cd ..
```

### 4. End-to-end smoke run

```bash
# Drop a PDF in crawler-data/, then:
cd crawler && uv run python main.py scan && uv run python main.py process-pending
cd ../indexer && uv run python main.py embed-pending --experiment baseline
uv run python main.py promote --experiment baseline --yes
cd ../agent && cp .env.example .env  # add your OPENROUTER_API_KEY
uv run python main.py chat
```

## Pull requests

- Keep PRs small and focused on one module where possible. Schema changes
  often span modules — call that out in the PR description.
- For each Python module that has a `tests/` directory, run `uv run pytest`
  before submitting. (`crawler/` and `indexer/` have tests today; `agent/`
  does not yet.)
- Update the relevant module `README.md` if user-facing behavior changes.
- Update `db/schema.sql` and the relevant module `CLAUDE.md` if you touch
  table ownership or invariants.

## Reporting issues

- Crawler bugs: include the PDF (or a public link) and the exact CLI you ran.
- Indexer bugs: include the experiment TOML and the output of
  `indexer status`.
- Agent bugs: include the model name (`AGENT_MODEL`), session id, and a
  redacted transcript. Never paste API keys.

## Adding a new adapter (indexer)

The fast path:

1. Implement the protocol in `indexer/src/protocols.py` as a new file under
   `indexer/src/<axis>/`.
2. Add a branch to that axis's `__init__.py::create()` mapping a `type` string
   to your constructor. Keep heavy imports inside the branch.
3. Write a new experiment TOML pointing at it.
4. Run `indexer embed-pending --experiment <yours>` and verify with `query`.
5. Promote only when you're sure (`indexer promote --experiment <yours> --yes`).

If your adapter introduces a new dependency, add it to the right
`pyproject.toml` and document it.
