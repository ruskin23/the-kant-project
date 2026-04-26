---
name: conventions
description: Code, comment, and tooling conventions for TheKantProject — Python style (uv, pydantic, psycopg async, import isolation), comment policy, error handling, and docs style. Use when writing or reviewing any code in this repo, especially before introducing a new file, dependency, or abstraction.
---

# Conventions

Defaults that apply across every module in TheKantProject. If you deviate, it should be deliberate — not accidental drift.

## Python

- **Python 3.11+** everywhere. Use modern syntax (`match`, PEP 604 unions `X | Y`, `from __future__ import annotations` is not required — the baseline is new enough).
- **Dependency management: `uv`.** `pyproject.toml` is the source of truth. Lockfile (`uv.lock`) is committed. Install with `uv sync`; run commands with `uv run …`.
- **No `requirements.txt`, no `poetry`, no `pip install`** scattered through docs.
- **Config via `pydantic-settings`.** Each module has a `src/config.py` exposing a `Settings` class with prefix `<MODULE>_` (e.g. `CRAWLER_`). `.env` files are supported. Do not read `os.environ` directly outside `config.py`.
- **Data models: pydantic.** No hand-rolled dataclasses for cross-module or DB-adjacent shapes.
- **Database: `psycopg` v3, async.** All DB work goes through a single `database.py` per module. No ORM. Write explicit SQL.
- **Logging: stdlib `logging`.** Get the logger via `logging.getLogger(__name__)`. `setup_logging()` lives in `config.py`. No `print()` in library code.
- **Errors:** raise specific exceptions. Do not swallow broad `except Exception:` unless you immediately record a structured error and re-raise or mark a manifest row `failed`.

## Import hygiene (this matters)

The crawler's CLI is designed so that fast commands (`scan`, `status`) cold-start in ~0.2s, and only ML-loading commands pay the ~3.5s `torch` / `sentence_transformers` import tax. Preserve this:

- `src/__init__.py` must stay empty. **Never add re-exports there.** A re-export pulls the entire package import graph into every `from src.foo import bar`, which re-introduces the ML cost for fast commands.
- Keep heavy ML imports in one module (e.g. `src/embedder.py`). Everything else imports that module only when it actually needs it.
- `main.py` is a stdlib-only dispatcher (see the `architecture` skill). Do not grow it.

## Comments and docstrings

Default to **no comments**. Code should be self-describing through naming. Only write a comment when the *why* is non-obvious — a hidden invariant, a workaround, a surprise. If removing the comment wouldn't confuse a future reader, don't write it.

- **No multi-paragraph docstrings.** One short line max for modules/classes/functions, and only if it adds information beyond the signature.
- **No "what" comments.** `# increment counter` above `counter += 1` is noise.
- **No task/PR/commit references** in comments (`# added for issue #123`, `# used by the scan flow`). Those belong in commit messages and PR descriptions.
- **No TODO/FIXME strewn through the code.** Track follow-ups in a real task list, not inline comments.

## File and module layout

Every Python module follows the same shape:

```
<module>/
├── main.py              # thin CLI dispatcher (stdlib only)
├── pyproject.toml
├── uv.lock
├── db/                  # SQL migrations (module-local until promoted)
├── scripts/             # user-facing helpers (view.py, etc.)
├── debug/               # ad-hoc inspection tools, not part of CLI surface
├── README.md            # user-facing
├── CLAUDE.md            # agent-facing
└── src/
    ├── __init__.py      # empty — leave it alone
    ├── config.py
    ├── models.py
    ├── database.py
    ├── <domain modules>
    └── cli/
        ├── <cmd>.py     # one runnable script per CLI subcommand
        └── ...
```

## Testing

- **Pytest** for Python. Test files live under `<module>/tests/` (mirrors `src/` layout).
- Prefer **integration tests** that hit a real Postgres (dev database) and the real sample PDF over heavy mocking. Mock the embedder only when the test is specifically about non-ML logic.
- The sample book `crawler-data/foundations-of-mathematics.pdf` is the canonical fixture for crawler/indexer end-to-end tests. Small, real, and already checked in locally.

## Docs

- Every module has **two** doc files: `README.md` (user-facing setup/usage) and `CLAUDE.md` (agent-facing: architecture, conventions local to the module, pitfalls).
- Keep the root `README.md` and `CLAUDE.md` in sync with module status when it changes. Stale status claims ("in progress" when something shipped months ago) are a recurring problem — check these when closing a milestone.
- Don't create planning/design docs as regular artifacts. One-off plans belong in the conversation or a PR description, not in-tree.

## UI

- **Vanilla HTML / CSS / JS** in `the-ui/static/`. No React, Vue, HTMX, Tailwind, or build step beyond what Electron needs.
- Electron main process owns DB and filesystem access; renderer uses IPC. Do not open DB connections from the renderer.
- Design direction is "Vector Reliquary II" — dark vitrined shell, gold/teal/sky accents, top nav, restrained ornamental framing. Tokens live in `the-ui/static/css/tokens.css`. Don't invent a new visual language; extend the existing tokens and components.

## Git

- Keep commits scoped to a single module where possible. Schema changes naturally span modules — call that out in the commit/PR.
- Don't commit secrets. `.env` files are gitignored; verify before adding new secret-bearing files.
