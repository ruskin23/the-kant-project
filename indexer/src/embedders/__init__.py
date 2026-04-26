"""Embedder adapter registry."""

from typing import Any

from ..protocols import Embedder


def create(type: str, options: dict[str, Any]) -> Embedder:
    if type == "sentence_transformer":
        from .sentence_transformer import SentenceTransformerEmbedder
        return SentenceTransformerEmbedder(**options)
    if type == "openai":
        from .openai_embedder import OpenAIEmbedder
        return OpenAIEmbedder(**options)
    raise ValueError(f"unknown embedder type: {type!r}")
