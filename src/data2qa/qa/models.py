"""The common QA record: typed enums, evidence references, and its JSON Schema.

This is the method-independent contract every generator (Direct / Ragas / ontology) must
emit (DESIGN.md §2, §8). It is defined before any model call so all methods share one schema.
Deterministic, corpus-grounded validation lives in :mod:`data2qa.qa.validation`; this module
only defines the shape and the content-addressed identifier.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from data2qa.ids import qa_id


class QAType(StrEnum):
    """QA taxonomy (DESIGN.md §8)."""

    information_lookup = "information_lookup"
    procedure_retrieval = "procedure_retrieval"
    troubleshooting = "troubleshooting"
    sequential_reasoning = "sequential_reasoning"
    conditional_reasoning = "conditional_reasoning"
    reverse_direction_reasoning = "reverse_direction_reasoning"


class ReasoningDirection(StrEnum):
    forward = "forward"
    reverse = "reverse"


class AnswerFormat(StrEnum):
    """Minimal typed answer vocabulary; extend only when a method needs a new format."""

    short_text = "short_text"
    boolean = "boolean"
    numeric = "numeric"
    ordered_steps = "ordered_steps"
    table = "table"


class ProvenanceKind(StrEnum):
    human = "human"
    model = "model"


class QAProvenance(BaseModel):
    """Who produced the QA. Completeness (model -> model_id + prompt_id) is checked in
    :mod:`data2qa.qa.validation` so it surfaces as a validation message, not a hard error."""

    model_config = ConfigDict(extra="forbid")

    kind: ProvenanceKind
    model_id: str | None = None
    prompt_id: str | None = None
    prompt_version: str | None = None


class EvidenceRef(BaseModel):
    """A reference from a QA into the corpus. Element ids are ordered; pages follow them."""

    model_config = ConfigDict(extra="forbid")

    document_id: str
    chunk_id: str
    element_ids: list[str]
    pages: list[int]


class QARecord(BaseModel):
    """A single method-independent QA record with grounded evidence and provenance."""

    model_config = ConfigDict(extra="forbid")

    qa_id: str
    qa_type: QAType
    direction: ReasoningDirection
    answer_format: AnswerFormat
    hop_count: int = Field(ge=1)
    question: str
    answer: str
    evidence: list[EvidenceRef]
    graph_path: list[str] | None = None
    provenance: QAProvenance
    split: str
    group_id: str
    qa_config_version: str
    schema_version: str


def compute_qa_id(question: str, answer: str, evidence: list[EvidenceRef]) -> str:
    """The canonical QA id for this content (used by authors and by validation alike)."""
    return qa_id(question, answer, [ref.model_dump(mode="json") for ref in evidence])


def qa_record_json_schema() -> dict:
    """The JSON Schema for :class:`QARecord` (source of the committed schema file)."""
    return QARecord.model_json_schema()
