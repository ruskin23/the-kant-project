"""OpenAI embedder — stub."""

import numpy as np


class OpenAIEmbedder:
    def __init__(self, **_: object) -> None:
        raise NotImplementedError(
            "OpenAIEmbedder is a stub. Implement with openai>=1.0 "
            "and set self.dim from the chosen model (e.g. text-embedding-3-small=1536)."
        )

    name: str = "openai"
    dim: int = 0

    def embed_documents(self, texts: list[str]) -> np.ndarray:  # pragma: no cover
        raise NotImplementedError

    def embed_query(self, text: str) -> np.ndarray:  # pragma: no cover
        raise NotImplementedError
