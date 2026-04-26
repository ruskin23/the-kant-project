"""Fixed-window chunker — stub. Will sub-chunk long extractions by token count."""

from typing import Iterable

from ..models import Chunk


class FixedWindowChunker:
    def __init__(self, **_: object) -> None:
        raise NotImplementedError(
            "FixedWindowChunker is a stub. Implementation should sub-chunk "
            "long extraction.content into overlapping windows (e.g. 400 tokens, "
            "50-token stride), emitting one Chunk per window with distinct sub_index."
        )

    name: str = "fixed_window"

    def chunk(self, extractions: Iterable[dict]) -> Iterable[Chunk]:  # pragma: no cover
        raise NotImplementedError
