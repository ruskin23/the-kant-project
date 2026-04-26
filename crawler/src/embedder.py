"""Sentence-embedding model wrapper."""

from typing import List

import numpy as np
from sentence_transformers import SentenceTransformer


class Embedder:
    """Encodes texts into embedding vectors."""

    def __init__(self, model_name: str = "all-MiniLM-L6-v2"):
        self.model_name = model_name
        self.model = SentenceTransformer(model_name)

    def encode(self, texts: List[str]) -> np.ndarray:
        if not texts:
            return np.array([])
        return self.model.encode(texts, convert_to_numpy=True)
