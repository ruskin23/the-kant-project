"""Data models shared across indexer adapters."""

from datetime import datetime
from typing import Any

import numpy as np
from pydantic import BaseModel, ConfigDict, Field


class Chunk(BaseModel):
    """A unit of text produced by a chunker, ready to be embedded.

    Provenance fields (book_id, extraction_id, sub_index) let us trace any
    retrieval hit back to a real location in a real book.
    """

    text: str
    book_id: int
    extraction_id: int
    sub_index: int = 0
    heading: str
    level: int
    page_start: int
    page_end: int


class EmbeddedChunk(BaseModel):
    """A chunk plus its vector, ready to be upserted into a store."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    chunk: Chunk
    vector: np.ndarray


class RetrievalResult(BaseModel):
    """A single retrieval hit with enough context to cite the source."""

    chunk_id: int
    score: float
    text: str
    book_id: int
    book_title: str
    extraction_id: int
    heading: str
    level: int
    page_start: int
    page_end: int


# ── Experiment config shape ───────────────────────────────────────────

class AdapterSpec(BaseModel):
    """One adapter selection: a `type` plus arbitrary adapter-specific config."""

    model_config = ConfigDict(extra="allow")
    type: str


class ExperimentConfig(BaseModel):
    """A declarative experiment — one pick per axis plus shared parameters."""

    name: str
    embedder: AdapterSpec
    chunker: AdapterSpec
    store: AdapterSpec
    retriever: AdapterSpec

    def adapter_options(self, spec: AdapterSpec) -> dict[str, Any]:
        """Return the non-`type` fields of an adapter spec as a plain dict."""
        return {k: v for k, v in spec.model_dump().items() if k != "type"}


# ── Embedding-run manifest row ────────────────────────────────────────

class EmbeddingRun(BaseModel):
    experiment: str
    book_id: int
    status: str = "pending"
    embedder: str
    chunker: str
    store: str
    chunk_count: int | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    error: str | None = None
