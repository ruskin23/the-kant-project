"""Retriever adapter registry."""

from typing import Any

from ..protocols import Embedder, Retriever, VectorStore


def create(
    type: str,
    options: dict[str, Any],
    *,
    embedder: Embedder,
    store: VectorStore,
) -> Retriever:
    if type == "dense":
        from .dense import DenseRetriever
        return DenseRetriever(embedder=embedder, store=store, **options)
    if type == "mmr":
        from .mmr import MMRRetriever
        return MMRRetriever(embedder=embedder, store=store, **options)
    if type == "hybrid":
        from .hybrid import HybridRetriever
        return HybridRetriever(embedder=embedder, store=store, **options)
    raise ValueError(f"unknown retriever type: {type!r}")
