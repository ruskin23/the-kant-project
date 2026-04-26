"""pgvector-backed VectorStore. One table per experiment: `embeddings_<name>`.

Each row holds a chunk's vector plus denormalized provenance (book_id,
extraction_id, heading, page range, text). Search is cosine similarity via the
`<=>` operator; we register the pgvector adapter on each connection so numpy
arrays round-trip cleanly.
"""

from __future__ import annotations

from typing import Optional

import numpy as np
import psycopg
from pgvector.psycopg import register_vector_async
from psycopg.rows import dict_row

from ..models import EmbeddedChunk, RetrievalResult

_VALID_SUFFIX = set("abcdefghijklmnopqrstuvwxyz0123456789_")


def _safe_table_name(experiment: str, prefix: str) -> str:
    """Map an experiment name to a safe SQL identifier.

    We allow `[a-z0-9_]` only — the experiment name is user-supplied and ends
    up as part of a CREATE TABLE statement, so we refuse anything else rather
    than try to quote it.
    """
    lowered = experiment.lower()
    if not lowered or any(ch not in _VALID_SUFFIX for ch in lowered):
        raise ValueError(
            f"experiment name must match [a-z0-9_]+; got {experiment!r}"
        )
    return f"{prefix}{lowered}"


class PgvectorStore:
    def __init__(
        self,
        *,
        experiment: str,
        database_url: str,
        table_prefix: str = "embeddings_",
        distance: str = "cosine",
    ) -> None:
        if distance != "cosine":
            raise ValueError("pgvector store currently only supports distance='cosine'")
        self._database_url = database_url
        self._table = _safe_table_name(experiment, table_prefix)
        self._distance = distance
        self.name = f"pgvector:{self._table}"

    async def _connect(self) -> psycopg.AsyncConnection:
        conn = await psycopg.AsyncConnection.connect(self._database_url)
        await register_vector_async(conn)
        return conn

    async def ensure_ready(self, dim: int) -> None:
        async with await self._connect() as conn:
            await conn.execute(
                f"""
                CREATE TABLE IF NOT EXISTS {self._table} (
                    id              SERIAL PRIMARY KEY,
                    book_id         INT NOT NULL REFERENCES books(id) ON DELETE CASCADE,
                    extraction_id   INT NOT NULL REFERENCES extractions(id) ON DELETE CASCADE,
                    sub_index       INT NOT NULL DEFAULT 0,
                    heading         TEXT,
                    level           INT,
                    page_start      INT,
                    page_end        INT,
                    text            TEXT NOT NULL,
                    embedding       vector({dim}) NOT NULL,
                    UNIQUE (extraction_id, sub_index)
                )
                """
            )
            await conn.execute(
                f"CREATE INDEX IF NOT EXISTS idx_{self._table}_book ON {self._table}(book_id)"
            )
            # ivfflat requires ANALYZE + a populated table for list tuning; we
            # create it lazily in a follow-up command once data exists.
            await conn.commit()

    async def upsert(self, chunks: list[EmbeddedChunk]) -> None:
        if not chunks:
            return
        rows = [
            (
                c.chunk.book_id,
                c.chunk.extraction_id,
                c.chunk.sub_index,
                c.chunk.heading,
                c.chunk.level,
                c.chunk.page_start,
                c.chunk.page_end,
                c.chunk.text,
                c.vector,
            )
            for c in chunks
        ]
        async with await self._connect() as conn:
            async with conn.cursor() as cur:
                await cur.executemany(
                    f"""
                    INSERT INTO {self._table}
                        (book_id, extraction_id, sub_index, heading, level,
                         page_start, page_end, text, embedding)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (extraction_id, sub_index) DO UPDATE SET
                        book_id    = EXCLUDED.book_id,
                        heading    = EXCLUDED.heading,
                        level      = EXCLUDED.level,
                        page_start = EXCLUDED.page_start,
                        page_end   = EXCLUDED.page_end,
                        text       = EXCLUDED.text,
                        embedding  = EXCLUDED.embedding
                    """,
                    rows,
                )
            await conn.commit()

    async def search(
        self,
        query_vector: np.ndarray,
        k: int,
        book_ids: Optional[list[int]] = None,
    ) -> list[RetrievalResult]:
        filter_sql = ""
        params: list = [query_vector, k]
        if book_ids:
            filter_sql = "WHERE e.book_id = ANY(%s)"
            params = [query_vector, book_ids, k]
        sql = f"""
            SELECT
                e.id AS chunk_id,
                1 - (e.embedding <=> %s) AS score,
                e.text,
                e.book_id,
                COALESCE(b.title, '') AS book_title,
                e.extraction_id,
                e.heading,
                e.level,
                e.page_start,
                e.page_end
            FROM {self._table} e
            JOIN books b ON b.id = e.book_id
            {filter_sql}
            ORDER BY e.embedding <=> %s
            LIMIT %s
        """
        # The cosine-distance operator appears twice (once for the score, once
        # for ORDER BY). Pass the query vector for both occurrences.
        if book_ids:
            ordered = [query_vector, book_ids, query_vector, k]
        else:
            ordered = [query_vector, query_vector, k]
        async with await self._connect() as conn:
            async with conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(sql, ordered)
                rows = await cur.fetchall()
        return [RetrievalResult(**row) for row in rows]

    async def delete_by_book(self, book_id: int) -> None:
        async with await self._connect() as conn:
            await conn.execute(f"DELETE FROM {self._table} WHERE book_id = %s", (book_id,))
            await conn.commit()
