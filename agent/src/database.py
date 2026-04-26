"""Database access for the agent.

Read-only from indexer's perspective: we query `source_files.live_experiment` to
discover which experiment is currently serving, then search that experiment's
`embeddings_<name>` table. We never write to indexer-owned tables or columns.
"""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Optional

import numpy as np
import psycopg
from pgvector.psycopg import register_vector_async
from psycopg.rows import dict_row

from .models import Hit, LiveExperiment


_VALID = set("abcdefghijklmnopqrstuvwxyz0123456789_")


def _safe_table(name: str) -> str:
    lowered = name.lower()
    if not lowered or any(ch not in _VALID for ch in lowered):
        raise ValueError(f"experiment name must match [a-z0-9_]+; got {name!r}")
    return f"embeddings_{lowered}"


async def fetch_live_experiment(
    database_url: str, experiments_dir: Path
) -> LiveExperiment:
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
    if not row or not row[0]:
        raise RuntimeError(
            "no live experiment found in source_files. "
            "Run `indexer promote --experiment <name>` first."
        )
    name = row[0]

    toml_path = experiments_dir / f"{name}.toml"
    if not toml_path.exists():
        raise RuntimeError(f"live experiment config not found: {toml_path}")
    with toml_path.open("rb") as f:
        cfg = tomllib.load(f)

    emb = cfg.get("embedder", {})
    emb_type = emb.get("type")
    if emb_type != "sentence_transformer":
        raise RuntimeError(
            f"agent only supports sentence_transformer embedder in v1; "
            f"live experiment {name!r} uses {emb_type!r}"
        )

    return LiveExperiment(
        name=name,
        embedder_type=emb_type,
        embedder_model=emb["model"],
        query_prefix=emb.get("query_prefix", ""),
        normalize=bool(emb.get("normalize", True)),
        table=_safe_table(name),
    )


async def search(
    database_url: str,
    table: str,
    query_vector: np.ndarray,
    k: int,
    book_ids: Optional[list[int]] = None,
) -> list[Hit]:
    if not all(ch in _VALID or ch == "_" for ch in table.removeprefix("embeddings_")):
        raise ValueError(f"unsafe table name: {table!r}")

    filter_sql = ""
    if book_ids:
        filter_sql = "WHERE e.book_id = ANY(%s)"

    sql = f"""
        SELECT
            e.id AS chunk_id,
            1 - (e.embedding <=> %s) AS score,
            e.text,
            e.book_id,
            COALESCE(b.title, '') AS book_title,
            e.heading,
            e.level,
            e.page_start,
            e.page_end
        FROM {table} e
        JOIN books b ON b.id = e.book_id
        {filter_sql}
        ORDER BY e.embedding <=> %s
        LIMIT %s
    """
    params: list = (
        [query_vector, book_ids, query_vector, k]
        if book_ids
        else [query_vector, query_vector, k]
    )

    async with await psycopg.AsyncConnection.connect(database_url) as conn:
        await register_vector_async(conn)
        async with conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(sql, params)
            rows = await cur.fetchall()
    return [Hit(**row) for row in rows]


async def list_books(database_url: str) -> list[dict]:
    async with await psycopg.AsyncConnection.connect(database_url) as conn:
        async with conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT b.id, b.title, b.authors, b.total_pages
                FROM books b
                JOIN source_files sf ON sf.book_id = b.id
                WHERE sf.embedding_status = 'processed'
                ORDER BY b.title
                """
            )
            return list(await cur.fetchall())
