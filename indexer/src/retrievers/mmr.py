"""Maximal-Marginal-Relevance retriever — stub.

Should wrap a dense retrieve() result: over-fetch (e.g. 4*k), then greedily
pick results that maximize score - lambda * max_similarity_to_already_picked.
"""

from ..models import RetrievalResult
from ..protocols import Embedder, VectorStore


class MMRRetriever:
    def __init__(self, **_: object) -> None:
        raise NotImplementedError(
            "MMRRetriever is a stub. Over-fetch from the dense path, then run "
            "greedy MMR selection over chunk vectors."
        )

    name: str = "mmr"

    async def retrieve(
        self,
        query: str,
        k: int | None = None,
        book_ids: list[int] | None = None,
    ) -> list[RetrievalResult]:  # pragma: no cover
        raise NotImplementedError
