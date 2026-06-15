"""Chunking strategies that preserve page provenance.

Each `Chunk` records the set of source pages it spans, so a retrieved chunk maps
back to one or more `PageRef`s for the page-level retrieval metric. The paper
notes a chunk may legitimately span consecutive pages; the window chunker
reproduces that, the page chunker keeps strict 1-page provenance.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from .data import PageRef
from .parsing import PageText


@dataclass
class Chunk:
    chunk_id: str
    doc_id: str
    pages: tuple[int, ...]  # 1-indexed source pages, sorted, deduplicated
    text: str

    @property
    def page_refs(self) -> set[PageRef]:
        return {PageRef(self.doc_id, p) for p in self.pages}


def _clean(text: str) -> str:
    return " ".join(text.split())


class PageChunker:
    """One chunk per page. Simplest faithful provenance."""

    def __init__(self, min_chunk_chars: int = 40):
        self.min_chunk_chars = min_chunk_chars

    def chunk_document(self, pages: list[PageText]) -> list[Chunk]:
        out: list[Chunk] = []
        for pt in pages:
            text = _clean(pt.text)
            if len(text) < self.min_chunk_chars:
                continue
            out.append(
                Chunk(
                    chunk_id=f"{pt.doc_id}::p{pt.page}",
                    doc_id=pt.doc_id,
                    pages=(pt.page,),
                    text=text,
                )
            )
        return out


class Chunker(Protocol):
    def chunk_document(self, pages: list[PageText]) -> list[Chunk]: ...


def make_chunker(
    strategy: str, chunk_size: int, chunk_overlap: int, min_chunk_chars: int
) -> Chunker:
    if strategy == "page":
        return PageChunker(min_chunk_chars=min_chunk_chars)
    if strategy == "window":
        # TODO impplemnt WindowChunker
        raise NotImplementedError("window chunker not yet implemented")
        # return WindowChunker(chunk_size, chunk_overlap, min_chunk_chars)
    raise ValueError(f"Unknown chunking strategy: {strategy!r}")
