"""Structured stage outputs for the two-stage direct generator.

These are the schemas the model must fill (stage 1 candidate facts, stage 2 QA drafts).
They are deliberately small and grounded in element ids; the pipeline derives pages from the
corpus and completes a validated :class:`data2qa.qa.models.QARecord` — the model never invents
page numbers or identifiers.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from data2qa.qa.models import AnswerFormat, QAType, ReasoningDirection


class CandidateFact(BaseModel):
    """A single candidate fact grounded in a chunk's elements (stage 1)."""

    model_config = ConfigDict(extra="forbid")

    chunk_id: str
    claim: str
    element_ids: list[str]


class CandidateFactList(BaseModel):
    """The stage-1 structured output: a list of candidate facts for one chunk."""

    model_config = ConfigDict(extra="forbid")

    facts: list[CandidateFact]


class GeneratedQA(BaseModel):
    """The stage-2 structured output: a QA draft to be completed into a QARecord."""

    model_config = ConfigDict(extra="forbid")

    question: str
    answer: str
    qa_type: QAType
    direction: ReasoningDirection
    answer_format: AnswerFormat
    hop_count: int = Field(ge=1)
    chunk_id: str
    element_ids: list[str]
    graph_path: list[str] | None = None
