"""Dense + BM25 hybrid retriever — stub.

Should run both paths, normalize their scores (e.g. reciprocal rank fusion),
and return the merged top-k. BM25 component could live in Postgres
(tsvector/ts_rank_cd) or a separate index.
"""

from ..models import RetrievalResult
from ..protocols import Embedder, VectorStore


class HybridRetriever:
    def __init__(self, **_: object) -> None:
        raise NotImplementedError(
            "HybridRetriever is a stub. Combine dense (vector) scores with a "
            "lexical score (BM25 via Postgres tsvector or a separate index) "
            "using reciprocal rank fusion."
        )

    name: str = "hybrid"

    async def retrieve(
        self,
        query: str,
        k: int | None = None,
        book_ids: list[int] | None = None,
    ) -> list[RetrievalResult]:  # pragma: no cover
        raise NotImplementedError
