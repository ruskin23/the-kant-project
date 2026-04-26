"""Adapter factories. Resolves `{type: "...", ...}` specs to concrete impls.

Each adapter package exposes a `create(options, **deps) -> Protocol` function,
keyed by the `type` string in the experiment config. This module is the only
place that knows the set of registered adapters.
"""

from __future__ import annotations

from typing import Any

from . import chunkers, embedders, retrievers, stores
from .models import AdapterSpec, ExperimentConfig
from .protocols import Chunker, Embedder, Retriever, VectorStore


def _options(spec: AdapterSpec) -> dict[str, Any]:
    return {k: v for k, v in spec.model_dump().items() if k != "type"}


def build_embedder(spec: AdapterSpec) -> Embedder:
    return embedders.create(spec.type, _options(spec))


def build_chunker(spec: AdapterSpec) -> Chunker:
    return chunkers.create(spec.type, _options(spec))


def build_store(spec: AdapterSpec, experiment: str, database_url: str) -> VectorStore:
    return stores.create(
        spec.type,
        _options(spec),
        experiment=experiment,
        database_url=database_url,
    )


def build_retriever(
    spec: AdapterSpec,
    *,
    embedder: Embedder,
    store: VectorStore,
) -> Retriever:
    return retrievers.create(spec.type, _options(spec), embedder=embedder, store=store)


def build_all(exp: ExperimentConfig, database_url: str) -> tuple[Embedder, Chunker, VectorStore, Retriever]:
    """Construct every adapter for an experiment. Order matters: store depends
    on the embedder's dim (via ensure_ready), and retriever composes both."""
    embedder = build_embedder(exp.embedder)
    chunker = build_chunker(exp.chunker)
    store = build_store(exp.store, experiment=exp.name, database_url=database_url)
    retriever = build_retriever(exp.retriever, embedder=embedder, store=store)
    return embedder, chunker, store, retriever
