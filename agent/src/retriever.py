"""Dense retriever bound to the currently live indexer experiment.

Resolves the live experiment from `source_files`, loads the matching embedder,
and runs cosine-similarity search against the per-experiment vector table.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from .database import fetch_live_experiment, search
from .embedder import QueryEmbedder
from .models import Hit, LiveExperiment


class Retriever:
    def __init__(
        self,
        *,
        database_url: str,
        experiment: LiveExperiment,
        embedder: QueryEmbedder,
    ) -> None:
        self._database_url = database_url
        self._experiment = experiment
        self._embedder = embedder

    @property
    def experiment_name(self) -> str:
        return self._experiment.name

    async def retrieve(
        self, query: str, k: int = 8, book_ids: Optional[list[int]] = None
    ) -> list[Hit]:
        vec = self._embedder.embed(query)
        return await search(
            self._database_url,
            self._experiment.table,
            vec,
            k=k,
            book_ids=book_ids,
        )


async def build_retriever(database_url: str, experiments_dir: Path) -> Retriever:
    exp = await fetch_live_experiment(database_url, experiments_dir)
    embedder = QueryEmbedder(
        model=exp.embedder_model,
        query_prefix=exp.query_prefix,
        normalize=exp.normalize,
    )
    return Retriever(database_url=database_url, experiment=exp, embedder=embedder)
