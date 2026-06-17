"""In-memory vector index + text retriever.

A brute-force normalized dot-product search (cosine) over a numpy matrix. For an
single domain (~10^4-10^5 chunks x a few hundred dims) this is fast and avoids a
FAISS dependency; swap in an ANN index behind `VectorIndex.search` if needed.

`Retriever` is the interface later phases implement for image / fusion / joint
retrieval. Persistence keeps vectors, chunk metadata, and per-page text together
so evaluation (incl. the faithfulness judge) can run from disk.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np

from .embedding import EmbeddingBackend
from .chunking import Chunk
from .data import PageRef

_log = logging.getLogger(__name__)


@dataclass
class RetrievedItem:
    chunk_id: str
    doc_id: str
    pages: tuple[int, ...]
    text: str
    score: float

    @property
    def page_refs(self) -> set[PageRef]:
        return {PageRef(self.doc_id, p) for p in self.pages}


class Retriever(Protocol):
    def retrieve(self, query: str, top_k: int) -> list[RetrievedItem]: ...


class VectorIndex:
    """Dense vectors aligned row-for-row with chunk metadata."""

    def __init__(self, vectors: np.ndarray, chunks: list[Chunk]):
        assert vectors.shape[0] == len(chunks), "vectors and chunks misaligned"
        self.vectors = vectors.astype(np.float32)
        self.chunks = chunks

    @classmethod
    def build(
        cls, chunks: list[Chunk], embedder: EmbeddingBackend, batch_size: int = 64
    ) -> "VectorIndex":
        texts = [c.text for c in chunks]
        _log.info("Embedding %d chunks with dim=%d", len(texts), embedder.dim)
        vectors = embedder.embed_texts(texts, batch_size=batch_size)
        return cls(vectors, chunks)
