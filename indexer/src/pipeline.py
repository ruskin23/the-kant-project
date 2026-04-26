"""Orchestrates embed-pending for a single experiment."""

from __future__ import annotations

import logging
from typing import Iterable

from .database import DatabaseManager
from .models import Chunk, EmbeddedChunk, EmbeddingRun, ExperimentConfig
from .protocols import Chunker, Embedder, VectorStore

logger = logging.getLogger(__name__)


class EmbeddingPipeline:
    def __init__(
        self,
        *,
        experiment: ExperimentConfig,
        embedder: Embedder,
        chunker: Chunker,
        store: VectorStore,
        db: DatabaseManager,
        batch_size: int = 64,
    ) -> None:
        self.experiment = experiment
        self.embedder = embedder
        self.chunker = chunker
        self.store = store
        self.db = db
        self.batch_size = batch_size

    async def run_book(self, book_id: int) -> int:
        """Chunk + embed + upsert every extraction for one book.

        Returns the number of chunks written. Caller is responsible for
        embedding_runs bookkeeping (mark_run_processing / processed / failed).
        """
        extractions = await self.db.get_extractions_for_book(book_id)
        if not extractions:
            logger.warning(f"book_id={book_id} has no extractions")
            return 0

        # Clear any prior chunks for this book in this store so re-runs are idempotent.
        await self.store.delete_by_book(book_id)

        chunks = list(self.chunker.chunk(extractions))
        if not chunks:
            return 0

        total = 0
        for batch in _batched(chunks, self.batch_size):
            vectors = self.embedder.embed_documents([c.text for c in batch])
            embedded = [EmbeddedChunk(chunk=c, vector=v) for c, v in zip(batch, vectors)]
            await self.store.upsert(embedded)
            total += len(embedded)
        return total

    async def run(self, book_ids: list[int] | None = None) -> dict:
        """Process every book that needs it under this experiment. If
        book_ids is given, restrict to those."""
        await self.store.ensure_ready(self.embedder.dim)

        if book_ids is None:
            targets = await self.db.get_books_needing_run(self.experiment.name)
        else:
            targets = [{"id": bid, "title": f"book_id={bid}"} for bid in book_ids]

        if not targets:
            return {"processed": 0, "failed": 0, "skipped": 0}

        processed = failed = 0
        store_name = self.store.name
        for target in targets:
            book_id = target["id"]
            title = target.get("title") or f"book_id={book_id}"
            run = EmbeddingRun(
                experiment=self.experiment.name,
                book_id=book_id,
                embedder=self.embedder.name,
                chunker=self.chunker.name,
                store=store_name,
            )
            await self.db.upsert_run_pending(run)
            await self.db.mark_run_processing(self.experiment.name, book_id)
            try:
                count = await self.run_book(book_id)
                await self.db.mark_run_processed(self.experiment.name, book_id, count)
                logger.info(f"  ok    {title}  ({count} chunks)")
                processed += 1
            except Exception as exc:
                logger.exception(f"failed embedding book_id={book_id}")
                await self.db.mark_run_failed(self.experiment.name, book_id, str(exc))
                failed += 1

        return {"processed": processed, "failed": failed, "skipped": 0}


def _batched(items: list, size: int) -> Iterable[list]:
    for i in range(0, len(items), size):
        yield items[i : i + size]
