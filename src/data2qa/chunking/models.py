"""The corpus chunk model and its JSON Schema."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

ChunkKind = Literal["narrative", "procedure", "table"]


class CorpusChunk(BaseModel):
    """A deterministic, provenance-preserving chunk of a canonical document."""

    model_config = ConfigDict(extra="forbid")

    chunk_id: str
    document_id: str
    chunk_index: int
    kind: ChunkKind
    heading_path: list[str]
    text: str
    element_ids: list[str]
    page_start: int
    page_end: int
    token_count: int
    chunk_config_version: str


def corpus_chunk_json_schema() -> dict:
    """The JSON Schema for :class:`CorpusChunk` (source of the committed schema file)."""
    return CorpusChunk.model_json_schema()
