"""One embedded chunk per extraction row. The simplest useful chunker."""

from __future__ import annotations

from typing import Iterable

from ..models import Chunk


class OnePerExtractionChunker:
    def __init__(self, *, max_chars: int | None = 8000, include_heading: bool = True) -> None:
        # max_chars is a coarse guard for runaway extractions; we measure in chars
        # rather than tokens here because the embedder owns its own truncation.
        # None disables the cap.
        self._max_chars = max_chars
        self._include_heading = include_heading
        self.name = "one_per_extraction"

    def chunk(self, extractions: Iterable[dict]) -> Iterable[Chunk]:
        for row in extractions:
            content = row["content"] or ""
            if self._max_chars is not None:
                content = content[: self._max_chars]
            text = (
                f"{row['heading']}\n\n{content}" if self._include_heading and row.get("heading") else content
            )
            if not text.strip():
                continue
            yield Chunk(
                text=text,
                book_id=row["book_id"],
                extraction_id=row["id"],
                sub_index=0,
                heading=row["heading"],
                level=row["level"],
                page_start=row["page_start"],
                page_end=row["page_end"],
            )
