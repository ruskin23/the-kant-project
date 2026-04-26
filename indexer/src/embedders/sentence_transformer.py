"""Sentence-transformers embedder. Covers MiniLM, bge-*, e5-*, etc.

Heavy ML import lives here and nowhere else in the indexer — this module is
imported only when an experiment actually uses it, so fast CLI commands
(`status`, `promote`) stay sub-second.
"""

from __future__ import annotations

import numpy as np
from sentence_transformers import SentenceTransformer


class SentenceTransformerEmbedder:
    def __init__(
        self,
        model: str = "BAAI/bge-small-en-v1.5",
        *,
        query_prefix: str = "",
        document_prefix: str = "",
        normalize: bool = True,
        batch_size: int = 32,
    ) -> None:
        self._model_name = model
        self._model = SentenceTransformer(model)
        self._query_prefix = query_prefix
        self._document_prefix = document_prefix
        self._normalize = normalize
        self._batch_size = batch_size
        # sentence-transformers renamed get_sentence_embedding_dimension → get_embedding_dimension;
        # fall back to the old name for older installs.
        get_dim = getattr(self._model, "get_embedding_dimension", None) or self._model.get_sentence_embedding_dimension
        self.dim = int(get_dim())
        self.name = f"sentence_transformer:{model}"

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        prepared = [self._document_prefix + t for t in texts] if self._document_prefix else texts
        vectors = self._model.encode(
            prepared,
            batch_size=self._batch_size,
            normalize_embeddings=self._normalize,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return np.asarray(vectors, dtype=np.float32)

    def embed_query(self, text: str) -> np.ndarray:
        prepared = self._query_prefix + text if self._query_prefix else text
        vector = self._model.encode(
            [prepared],
            normalize_embeddings=self._normalize,
            convert_to_numpy=True,
            show_progress_bar=False,
        )[0]
        return np.asarray(vector, dtype=np.float32)
