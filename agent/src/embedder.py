"""Query-time embedder. Isolated module so heavy ML imports don't bleed into
fast CLI paths."""

from __future__ import annotations

import numpy as np
from sentence_transformers import SentenceTransformer


class QueryEmbedder:
    def __init__(self, *, model: str, query_prefix: str = "", normalize: bool = True) -> None:
        self._model = SentenceTransformer(model)
        self._query_prefix = query_prefix
        self._normalize = normalize
        get_dim = getattr(
            self._model, "get_embedding_dimension", None
        ) or self._model.get_sentence_embedding_dimension
        self.dim = get_dim()

    def embed(self, text: str) -> np.ndarray:
        prefixed = f"{self._query_prefix}{text}" if self._query_prefix else text
        vec = self._model.encode(
            [prefixed],
            normalize_embeddings=self._normalize,
            convert_to_numpy=True,
        )[0]
        return np.asarray(vec, dtype=np.float32)
