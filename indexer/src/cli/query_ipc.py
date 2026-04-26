"""Long-running JSONL stdin/stdout retrieval daemon used by the UI.

Builds the retriever once for the active (or specified) experiment, then loops
over `{"type":"search","text":"...","k":N,"reqId":"..."}` requests on stdin and
emits `{"type":"results","reqId":"...","results":[...]}` (or "error") on stdout.

stderr is free-form log output. stdout must stay JSONL.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys

import psycopg

from src.config import Settings, load_experiment, setup_logging
from src.registry import build_all


def _emit(event: dict) -> None:
    sys.stdout.write(json.dumps(event) + "\n")
    sys.stdout.flush()


async def _fetch_live_experiment(database_url: str) -> str | None:
    try:
        async with await psycopg.AsyncConnection.connect(database_url) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT live_experiment
                    FROM source_files
                    WHERE embedding_status = 'processed'
                      AND live_experiment IS NOT NULL
                    GROUP BY live_experiment
                    ORDER BY COUNT(*) DESC
                    LIMIT 1
                    """
                )
                row = await cur.fetchone()
                return row[0] if row and row[0] else None
    except Exception:
        return None


async def _run(args: argparse.Namespace) -> None:
    settings = Settings()
    experiment_name = args.experiment or await _fetch_live_experiment(settings.database_url) or settings.active_experiment

    print(f"[query-ipc] loading experiment={experiment_name!r}", file=sys.stderr)
    exp = load_experiment(experiment_name, settings.experiments_dir)
    _, _, _, retriever = build_all(exp, settings.database_url)
    print(f"[query-ipc] ready", file=sys.stderr)

    _emit({"type": "ready", "experiment": experiment_name})

    loop = asyncio.get_event_loop()
    while True:
        line = await loop.run_in_executor(None, sys.stdin.readline)
        if not line:
            return
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as e:
            _emit({"type": "error", "message": f"bad json: {e}"})
            continue
        if msg.get("type") == "search":
            req_id = msg.get("reqId", "")
            text = msg.get("text", "")
            k = int(msg.get("k") or 8)
            book_ids = msg.get("bookIds") or None
            if not text:
                _emit({"type": "error", "reqId": req_id, "message": "empty text"})
                continue
            try:
                results = await retriever.retrieve(text, k=k, book_ids=book_ids)
                _emit({
                    "type": "results",
                    "reqId": req_id,
                    "experiment": experiment_name,
                    "results": [
                        {
                            "chunk_id": r.chunk_id,
                            "score": float(r.score),
                            "text": r.text,
                            "book_id": r.book_id,
                            "book_title": r.book_title,
                            "extraction_id": r.extraction_id,
                            "heading": r.heading,
                            "level": r.level,
                            "page_start": r.page_start,
                            "page_end": r.page_end,
                        }
                        for r in results
                    ],
                })
            except Exception as e:
                _emit({"type": "error", "reqId": req_id, "message": str(e)})
        elif msg.get("type") == "ping":
            _emit({"type": "pong"})
        else:
            _emit({"type": "error", "message": f"unknown request type: {msg.get('type')!r}"})


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="indexer query-ipc",
        description="Long-running retrieval daemon (JSONL over stdin/stdout).",
    )
    parser.add_argument("--experiment", default=None,
                        help="Experiment name (defaults to live experiment from DB, or settings.active_experiment).")
    parser.add_argument("--log-level", default="WARNING",
                        choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    args = parser.parse_args()
    setup_logging(args.log_level)
    asyncio.run(_run(args))


if __name__ == "__main__":
    main()
