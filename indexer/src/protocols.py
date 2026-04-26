"""The four swappable abstractions the indexer is built around.

Adding a new embedder / chunker / store / retriever = implement the relevant
Protocol, register it in the matching adapter package's __init__.py, and point
an experiment TOML at the new `type`. No core changes.
"""

from __future__ import annotations

from typing import Iterable, Protocol, runtime_checkable

import numpy as np

from .models import Chunk, EmbeddedChunk, RetrievalResult


@runtime_checkable
class Embedder(Protocol):
    """Turns text into fixed-length vectors. Distinguishes documents vs queries."""

    name: str
    dim: int

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        """Shape: (len(texts), self.dim). Batched."""
        ...

    def embed_query(self, text: str) -> np.ndarray:
        """Shape: (self.dim,). Some models prompt queries and documents differently."""
        ...


@runtime_checkable
class Chunker(Protocol):
    """Turns extraction rows into embeddable chunks with provenance."""

    name: str

    def chunk(self, extractions: Iterable[dict]) -> Iterable[Chunk]:
        """Input rows are extractions joined with book_id (dicts from database.py)."""
        ...


@runtime_checkable
class VectorStore(Protocol):
    """Persists and searches embedded chunks for one experiment."""

    name: str

    async def ensure_ready(self, dim: int) -> None:
        """Create the backing collection/table for this experiment if needed."""
        ...

    async def upsert(self, chunks: list[EmbeddedChunk]) -> None: ...

    async def search(
        self,
        query_vector: np.ndarray,
        k: int,
        book_ids: list[int] | None = None,
    ) -> list[RetrievalResult]:
        """Top-k by cosine similarity. Optionally filter to a subset of books."""
        ...

    async def delete_by_book(self, book_id: int) -> None: ...


@runtime_checkable
class Retriever(Protocol):
    """End-to-end retrieval: query string in, ranked hits out.

    Concrete retrievers compose an Embedder + VectorStore, and may wrap a base
    retriever to add reranking, diversity, hybrid-search, query expansion, etc.
    """

    name: str

    async def retrieve(
        self,
        query: str,
        k: int = 10,
        book_ids: list[int] | None = None,
    ) -> list[RetrievalResult]:
        ...
