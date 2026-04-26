# the-ui

Local Electron dashboard for **[The Kant Project](../README.md)** — inspect
the library, browse extractions side-by-side with the source PDF, run vector
queries against the live experiment, and chat with the agent.

Vanilla HTML/CSS/JS in the renderer (no React/Vue). The main process spawns
the agent and indexer as Python subprocesses and talks to them over a JSONL
IPC protocol. Postgres is queried directly from the main process via `pg`.

## Pages

- **Dashboard** — signals from the shared DB (recent crawls, embed runs, chat sessions).
- **Library** — every book in `source_files`, with status.
- **Viewer** — extractions and TOC alongside the source PDF in an iframe.
- **Index** — query the live indexer experiment via `query-ipc`.
- **Chat** — talk to the agent; tokens stream in.

## Setup

Requires Node.js 20+ and the rest of the monorepo set up:

1. Postgres with `pgvector`, schema applied (`psql -d knowbase -f ../db/schema.sql`).
2. Crawler dependencies installed (`cd ../crawler && uv sync`).
3. Indexer dependencies installed (`cd ../indexer && uv sync`).
4. Agent dependencies installed and `OPENROUTER_API_KEY` set in `agent/.env`
   (`cd ../agent && uv sync`).
5. At least one book crawled, embedded, and the experiment promoted to live.

```bash
cd the-ui
npm install
npm start            # launches Electron
npm run debug        # exposes a Chrome DevTools port at 9222
```

## Configuration

| Env var                      | Default                              | Notes |
|------------------------------|--------------------------------------|-------|
| `CRAWLER_DATABASE_URL`       | `postgresql://localhost/knowbase`    | Used by the main process for direct DB queries. |
| `KNOWBASE_UI_REMOTE_DEBUG`   | unset                                | Set by `npm run debug` to expose a remote debugging port. |

The agent and indexer subprocesses inherit their own env (`AGENT_*` /
`INDEXER_*` / `OPENROUTER_API_KEY`) from the parent shell.

## Architecture notes

- `electron/main.js` — main process. Owns the Postgres pool, spawns the
  agent (`uv run python main.py chat --ipc`) and indexer
  (`uv run python main.py query-ipc`) subprocesses, and brokers IPC between
  them and the renderer.
- `electron/preload.js` — exposes a narrow `window.knowbase.*` surface to
  the renderer via `contextBridge`. The renderer never sees Node.
- `static/` — `index.html`, CSS (Vector Reliquary II design system) and the
  vanilla JS app (hash router, state container, page modules).
