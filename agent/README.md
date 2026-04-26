# agent

Chat agent over TheKantProject indexer. Uses the [OpenAI Agents
SDK](https://github.com/openai/openai-agents-python) routed through
[OpenRouter](https://openrouter.ai/) (OpenAI-compatible) so you can pick any
model OpenRouter exposes. The agent has a retrieval tool that searches
whichever indexer experiment is currently live.

> **Heads up — paid API calls.** Every `chat` invocation talks to OpenRouter
> and is billed against your OpenRouter account. Pick a cheap model via
> `AGENT_MODEL` while you're poking around.

## Setup

```bash
cd agent
uv sync

# Put your OpenRouter key in agent/.env (or export it).
echo 'OPENROUTER_API_KEY=sk-or-v1-...' > .env
```

Prerequisites:

1. Postgres `knowbase` database with schema applied (`psql -d knowbase -f ../db/schema.sql`).
2. At least one book crawled (`crawler scan && crawler process-pending`).
3. An indexer experiment embedded and promoted:
   ```bash
   cd ../indexer
   uv run python main.py embed-pending --experiment baseline
   uv run python main.py promote --experiment baseline --yes
   ```

## Usage

```bash
# Interactive REPL (default)
uv run python main.py chat

# Reuse a named session across invocations (conversation memory persists)
uv run python main.py chat --session research-a

# One-shot (non-interactive)
uv run python main.py chat --once "what is a set, according to the foundations book?"

# IPC mode (used by the-ui — JSONL requests on stdin, JSONL events on stdout)
uv run python main.py chat --ipc
```

The agent streams responses token-by-token. Tool calls are annotated inline
(e.g. `[tool: search_knowbase]`).

## Configuration (`AGENT_*` env vars)

| Variable                 | Default                             | Notes |
|--------------------------|-------------------------------------|-------|
| `AGENT_DATABASE_URL`     | `postgresql://localhost/knowbase`   | Shared DB. Also stores conversation history. |
| `AGENT_MODEL`            | `moonshotai/kimi-k2.6`              | Any model OpenRouter routes to. |
| `AGENT_EXPERIMENTS_DIR`  | `../indexer/experiments`            | Where to find `<experiment>.toml` configs. |
| `AGENT_DEFAULT_K`        | `8`                                 | Default retrieval `k`. |
| `AGENT_MAX_K`            | `25`                                | Upper bound the tool accepts. |
| `OPENROUTER_API_KEY`     | *(required)*                        | OpenRouter API key. |
| `OPENROUTER_BASE_URL`    | `https://openrouter.ai/api/v1`      | Override if you proxy OpenRouter. |

Conversation history is persisted in the shared Postgres database
(`chat_sessions` / `chat_messages` tables); there is no separate SQLite file.

## How it works

1. On startup, the agent reads `source_files.live_experiment` to discover
   which experiment is serving (the one most recently `promote`d by the
   indexer).
2. It loads that experiment's config from `<AGENT_EXPERIMENTS_DIR>/<name>.toml`
   to get the embedder model and query prefix.
3. A `sentence_transformers` query embedder is loaded once.
4. The `search_knowbase` tool embeds each query and runs cosine-distance
   search against the `embeddings_<experiment>` table.
5. The Agents SDK handles tool-calling and streaming. Conversation memory is
   stored via a custom `PostgresSession` (`src/session.py`) — a drop-in
   replacement for the SDK's `SQLiteSession` that keeps all module state in
   the shared Postgres database.

v1 only supports the `sentence_transformer` embedder type (matching the
baseline). Other embedder types will error on startup — extend
`agent/src/embedder.py` when a new type is promoted to live.
