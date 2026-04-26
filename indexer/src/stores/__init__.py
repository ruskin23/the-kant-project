"""Vector-store adapter registry."""

from typing import Any

from ..protocols import VectorStore


def create(
    type: str,
    options: dict[str, Any],
    *,
    experiment: str,
    database_url: str,
) -> VectorStore:
    if type == "pgvector":
        from .pgvector_store import PgvectorStore
        return PgvectorStore(experiment=experiment, database_url=database_url, **options)
    raise ValueError(f"unknown vector store type: {type!r}")
