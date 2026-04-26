"""Chunker adapter registry."""

from typing import Any

from ..protocols import Chunker


def create(type: str, options: dict[str, Any]) -> Chunker:
    if type == "one_per_extraction":
        from .one_per_extraction import OnePerExtractionChunker
        return OnePerExtractionChunker(**options)
    if type == "fixed_window":
        from .fixed_window import FixedWindowChunker
        return FixedWindowChunker(**options)
    raise ValueError(f"unknown chunker type: {type!r}")
