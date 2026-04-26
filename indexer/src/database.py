"""Indexer database ops: embedding_runs CRUD, extraction reads, live promotion."""

from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import datetime
from typing import AsyncIterator, List, Optional

import psycopg
from psycopg.rows import dict_row

from .models import EmbeddingRun


class DatabaseManager:
    def __init__(self, connection_string: str) -> None:
        self.connection_string = connection_string

    @asynccontextmanager
    async def connection(self) -> AsyncIterator[psycopg.AsyncConnection]:
        async with await psycopg.AsyncConnection.connect(self.connection_string) as conn:
            yield conn

    # ── Extraction reads (for embedding) ─────────────────────────────

    async def get_books_needing_run(self, experiment: str) -> list[dict]:
        """Books that have been segmented but have no processed embedding_run
        for this experiment (status missing, pending, or failed)."""
        async with self.connection() as conn:
            async with conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    """
                    SELECT b.id, b.title
                    FROM books b
                    WHERE NOT EXISTS (
                        SELECT 1 FROM embedding_runs r
                        WHERE r.book_id = b.id
                          AND r.experiment = %s
                          AND r.status = 'processed'
                    )
                    ORDER BY b.id
                    """,
                    (experiment,),
                )
                return await cur.fetchall()

    async def get_extractions_for_book(self, book_id: int) -> list[dict]:
        async with self.connection() as conn:
            async with conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    """
                    SELECT id, book_id, heading, content, level,
                           page_start, page_end, line_start, line_end
                    FROM extractions
                    WHERE book_id = %s
                    ORDER BY page_start, line_start
                    """,
                    (book_id,),
                )
                return await cur.fetchall()

    # ── embedding_runs CRUD ─────────────────────────────────────────

    async def upsert_run_pending(self, run: EmbeddingRun) -> None:
        async with self.connection() as conn:
            await conn.execute(
                """
                INSERT INTO embedding_runs
                    (experiment, book_id, status, embedder, chunker, store, started_at)
                VALUES (%s, %s, 'pending', %s, %s, %s, NULL)
                ON CONFLICT (experiment, book_id) DO UPDATE SET
                    status   = 'pending',
                    embedder = EXCLUDED.embedder,
                    chunker  = EXCLUDED.chunker,
                    store    = EXCLUDED.store,
                    error    = NULL
                """,
                (run.experiment, run.book_id, run.embedder, run.chunker, run.store),
            )
            await conn.commit()

    async def mark_run_processing(self, experiment: str, book_id: int) -> None:
        async with self.connection() as conn:
            await conn.execute(
                """
                UPDATE embedding_runs
                SET status = 'processing', started_at = NOW(), error = NULL
                WHERE experiment = %s AND book_id = %s
                """,
                (experiment, book_id),
            )
            await conn.commit()

    async def mark_run_processed(
        self, experiment: str, book_id: int, chunk_count: int
    ) -> None:
        async with self.connection() as conn:
            await conn.execute(
                """
                UPDATE embedding_runs
                SET status = 'processed', finished_at = NOW(),
                    chunk_count = %s, error = NULL
                WHERE experiment = %s AND book_id = %s
                """,
                (chunk_count, experiment, book_id),
            )
            await conn.commit()

    async def mark_run_failed(
        self, experiment: str, book_id: int, error: str
    ) -> None:
        async with self.connection() as conn:
            await conn.execute(
                """
                UPDATE embedding_runs
                SET status = 'failed', finished_at = NOW(), error = %s
                WHERE experiment = %s AND book_id = %s
                """,
                (error, experiment, book_id),
            )
            await conn.commit()

    async def run_summary(self, experiment: str) -> dict:
        async with self.connection() as conn:
            async with conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    """
                    SELECT status, COUNT(*) AS count
                    FROM embedding_runs
                    WHERE experiment = %s
                    GROUP BY status
                    """,
                    (experiment,),
                )
                rows = await cur.fetchall()
        out = {row["status"]: row["count"] for row in rows}
        out["total"] = sum(out.values())
        return out

    # ── Live promotion (writes source_files.embedding_*) ────────────

    async def promote_experiment(self, experiment: str) -> dict:
        """Set `experiment` as live: for every source_files row whose book_id
        has a processed embedding_run under this experiment, mark
        embedding_status='processed', live_experiment=<experiment>,
        embedded_at=NOW(). Books without a successful run are marked 'pending'.

        Returns a summary dict."""
        async with self.connection() as conn:
            async with conn.cursor(row_factory=dict_row) as cur:
                # Success path.
                await cur.execute(
                    """
                    UPDATE source_files sf
                    SET embedding_status = 'processed',
                        live_experiment  = %s,
                        embedded_at      = NOW(),
                        embedding_error  = NULL
                    FROM embedding_runs r
                    WHERE r.experiment = %s
                      AND r.status = 'processed'
                      AND r.book_id = sf.book_id
                    RETURNING sf.id
                    """,
                    (experiment, experiment),
                )
                promoted = len(await cur.fetchall())

                # Any source_files row without a processed run for this experiment
                # is reset to pending under the new live experiment.
                await cur.execute(
                    """
                    UPDATE source_files sf
                    SET embedding_status = 'pending',
                        live_experiment  = %s,
                        embedded_at      = NULL
                    WHERE NOT EXISTS (
                        SELECT 1 FROM embedding_runs r
                        WHERE r.experiment = %s
                          AND r.status = 'processed'
                          AND r.book_id = sf.book_id
                    )
                    """,
                    (experiment, experiment),
                )
            await conn.commit()
        return {"promoted": promoted, "experiment": experiment}
