"""Provider-agnostic text-embedding interface.

Returns L2-normalized float32 vectors, so cosine similarity reduces to a dot product in the index. `embed_queries` is seperate from `embed_texts` so instruction-tuned models (BGE) can apply a query prefix.
"""

from __future__ import annotations

import os
from abc import ABC, abstractmethod

import numpy as np


def _l2_normalize(vectors: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return (vectors / norms).astype(np.float32)


class EmbeddingBackend(ABC):
    dim: int

    @abstractmethod
    def embed_texts(self, texts: list[str], batch_size: int = 64) -> np.ndarray:
        """Embed corpus passages. Returns (n, dim) float32, L2-normalized."""

    def embed_queries(self, queries: list[str], batch_size: int = 64) -> np.ndarray:
        """Embed retrieval queries. By default, same as embed_texts, but can be overridden for instruction-tuned models."""
        return self.embed_texts(queries, batch_size)


class LocalEmbeddingBackend(EmbeddingBackend):
    """sentence-transformers model running locally (no API calls)."""

    def __init__(self, model: str = "BAAI/bge-small-en-v1.5", query_instruction: str = ""):
        from sentence_transformers import SentenceTransformer  # lazy

        self.model = SentenceTransformer(model)
        self.query_instruction = query_instruction
        self.dim = int(self.model.get_sentence_embedding_dimension())

    def _encode(self, texts: list[str], batch_size: int) -> np.ndarray:
        emb = self.model.encode(
            texts,
            batch_size=batch_size,
            show_progress_bar=len(texts) > 2000,
            convert_to_numpy=True,
            normalize_embeddings=False,
        )
        return _l2_normalize(np.asarray(emb, dtype=np.float32))

    def embed_texts(self, texts: list[str], batch_size: int = 64) -> np.ndarray:
        return self._encode(texts, batch_size)

    def embed_queries(self, queries: list[str], batch_size: int = 64) -> np.ndarray:
        if self.query_instruction:
            queries = [self.query_instruction + q for q in queries]
        return self._encode(queries, batch_size)


def make_embedding_backend(
    backend: str, model: str, query_instruction: str = ""
) -> EmbeddingBackend:
    if backend == "local":
        return LocalEmbeddingBackend(model=model, query_instruction=query_instruction)
    if backend == "openai":
        return OpenAIEmbeddingBackend(model=model)
    raise ValueError(f"Unknown embedding backend: {backend!r}")
