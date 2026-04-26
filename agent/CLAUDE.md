# CLAUDE.md

Guidance for Claude Code working in the `agent/` module. See `../CLAUDE.md`
for repo-wide context and `../.claude/skills/architecture/SKILL.md` for the
cross-module picture.

## What this module is

A chat agent over the indexer, built on the OpenAI Agents SDK. The agent
exposes two tools: `search_knowbase` (dense retrieval over the live
experiment's `embeddings_<name>` table) and `list_indexed_books`. Conversation
history persists across turns via `PostgresSession` (`src/session.py`), a
Session-protocol implementation that writes to the shared `chat_sessions` /
`chat_messages` tables in `db/schema.sql`. We do not use the SDK's default
`SQLiteSession` — keeping all module state in one Postgres database is the
project rule.

## Commands

```bash
uv sync
# Put OPENROUTER_API_KEY in agent/.env or export it.
export OPENROUTER_API_KEY=sk-or-v1-...

uv run python main.py chat
uv run python main.py chat --session my-session
uv run python main.py chat --once "what is a group?"
uv run python main.py chat --ipc        # JSONL stdin/stdout for the UI
```

Routing goes through OpenRouter (OpenAI-compatible) — `src/agent.py` builds
an `AsyncOpenAI(base_url=settings.openrouter_base_url)` client and wraps it
in `OpenAIChatCompletionsModel`. The Agents SDK doesn't need a real OpenAI
key; tracing is disabled (`set_tracing_disabled(True)`) because the SDK's
exporter would expect one.

## Architectural invariants — don't break these

1. **No Python imports from `indexer/`.** Cross-module handoff is via the
   database. The agent reads `source_files.live_experiment` and queries
   `embeddings_<name>` directly. If you find yourself wanting
   `from indexer.src... import ...`, stop and promote the shared code to a
   top-level package first (see `../.claude/skills/architecture/SKILL.md`).
2. **Read-only against indexer-owned state.** Never write to
   `embedding_runs`, `embeddings_<name>`, or `source_files.embedding_*`. The
   agent is a consumer, not a producer.
3. **Heavy imports stay isolated.** `sentence_transformers` imports live in
   `src/embedder.py`; the `agents` package imports live in `src/tools.py`,
   `src/agent.py`, and `src/cli/chat.py`. `src/__init__.py` stays empty. The
   `chat` command is the only command and is allowed to be slow to cold-start
   (ML + OpenAI SDK loads); if we add fast commands (e.g. `status`), keep
   their import graph clean.
4. **One live experiment, one embedder.** The retriever is built once per
   CLI invocation against whatever `source_files.live_experiment` currently
   points at. Multi-experiment queries are out of scope for v1.

## Tool design notes

- `search_knowbase` returns a formatted markdown-ish string (numbered list
  with citations + passage text). LLMs handle text better than JSON for this
  shape; the citations are easier to weave into the final answer.
- The tool clamps `k` to `AGENT_MAX_K` to avoid runaway context use.
- Tool state (the `Retriever` instance) is module-level in `src/tools.py`,
  bound via `bind()` before the agent runs. This keeps tool signatures clean
  and works because each CLI invocation builds exactly one agent.

## Adding a new tool

1. Write an async function under `src/tools.py`, decorated with
   `@function_tool`. Write a clear docstring — the LLM uses it to decide when
   to call the tool.
2. Add it to the `tools=[...]` list in `src/agent.py`.
3. If the tool needs shared state, extend `bind()` in `src/tools.py`.

## Adding a new embedder type

If a future indexer experiment is promoted that uses a non-`sentence_transformer`
embedder, extend `src/embedder.py` to cover the new type and update the guard in
`src/database.py::fetch_live_experiment`. The split between query embedder and
index-time embedder is intentional — this module only ever embeds queries.

## Known limitations

- No tracing UI integration yet. The Agents SDK supports OpenTelemetry; wire
  it up when we have somewhere to send traces.
- No book-scoped filtering UX — the tool accepts `book_ids`, but the agent has
  to discover them via `list_indexed_books` and decide to pass them. Works,
  but could be more explicit.
- `moonshotai/kimi-k2.6` is the default model. Swap via `AGENT_MODEL` to any
  model id OpenRouter routes to.
