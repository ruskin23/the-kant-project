"""Plain top-k cosine retrieval. The baseline everything else is measured against."""

from __future__ import annotations

from ..models import RetrievalResult
from ..protocols import Embedder, VectorStore


class DenseRetriever:
    def __init__(self, *, embedder: Embedder, store: VectorStore, k: int = 10) -> None:
        self._embedder = embedder
        self._store = store
        self._default_k = k
        self.name = f"dense(k={k})"

    async def retrieve(
        self,
        query: str,
        k: int | None = None,
        book_ids: list[int] | None = None,
    ) -> list[RetrievalResult]:
        vector = self._embedder.embed_query(query)
        return await self._store.search(vector, k or self._default_k, book_ids=book_ids)
