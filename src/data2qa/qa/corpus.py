"""A read-only corpus index used to validate QA references.

Built from one canonical document plus its ``chunks.jsonl``. It answers the questions the
reference checks need: does a document/chunk/element exist, which chunk owns an element, and
what page an element is on. Purely in-memory and deterministic (no model call).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from data2qa.canonical import CanonicalDocument, load_canonical_document
from data2qa.chunking.models import CorpusChunk


@dataclass
class Corpus:
    """Reference index over a single canonical document and its chunks."""

    document_ids: set[str] = field(default_factory=set)
    element_page: dict[str, int] = field(default_factory=dict)
    chunk_document: dict[str, str] = field(default_factory=dict)
    chunk_elements: dict[str, set[str]] = field(default_factory=dict)

    @classmethod
    def from_document_and_chunks(
        cls, document: CanonicalDocument, chunks: list[CorpusChunk]
    ) -> Corpus:
        corpus = cls(document_ids={document.document_id})
        for element in document.elements:
            corpus.element_page[element.element_id] = element.page_number
        for chunk in chunks:
            corpus.chunk_document[chunk.chunk_id] = chunk.document_id
            corpus.chunk_elements[chunk.chunk_id] = set(chunk.element_ids)
        return corpus


def load_corpus(canonical_path: str | Path, chunks_path: str | Path) -> Corpus:
    """Load a canonical document and its ``chunks.jsonl`` into a reference index."""
    document = load_canonical_document(canonical_path)
    chunks = [
        CorpusChunk.model_validate_json(line)
        for line in Path(chunks_path).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    return Corpus.from_document_and_chunks(document, chunks)
