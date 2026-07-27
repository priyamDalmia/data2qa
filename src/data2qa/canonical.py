"""Canonical document model, provenance invariants, and fixture loader.

This is the universal representation every downstream method consumes (DESIGN.md §2).
It validates document metadata, elements, and provenance per docs/DATA_CONTRACT.md.

Provisional decisions (recorded as open design questions, not resolved here):
- `element_type` is a free-form non-empty string, not a fixed vocabulary.
- `bounding_box` carries four floats with no asserted normalisation semantics.
"""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, field_validator, model_validator


class BoundingBox(BaseModel):
    """A rectangle on a page. Coordinate normalisation is an open design question."""

    model_config = ConfigDict(extra="forbid")

    x0: float
    y0: float
    x1: float
    y1: float


class Element(BaseModel):
    """A single extracted element with its provenance back to a document."""

    model_config = ConfigDict(extra="forbid")

    element_id: str
    document_id: str
    page_number: int
    element_type: str
    text: str
    cleaned_text: str | None = None
    heading_path: list[str] = []
    reading_order: int
    parent_element_id: str | None = None
    bounding_box: BoundingBox | None = None
    confidence: float

    @field_validator("text", "element_type")
    @classmethod
    def _non_empty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be empty")
        return value

    @field_validator("page_number")
    @classmethod
    def _page_one_based(cls, value: int) -> int:
        if value < 1:
            raise ValueError("page_number is one-based and must be >= 1")
        return value


class CanonicalDocument(BaseModel):
    """A validated canonical document: metadata + elements + provenance invariants."""

    model_config = ConfigDict(extra="forbid")

    # Required metadata (docs/DATA_CONTRACT.md).
    document_id: str
    source_filename: str
    source_hash: str
    language: str
    page_count: int
    extractor_name: str
    extractor_version: str
    extraction_config_hash: str

    # Optional descriptive metadata.
    product_family: str | None = None
    product_model: str | None = None
    manufacturer: str | None = None
    document_version: str | None = None
    licence: str | None = None

    elements: list[Element] = []

    @field_validator("page_count")
    @classmethod
    def _positive_page_count(cls, value: int) -> int:
        if value < 1:
            raise ValueError("page_count must be >= 1")
        return value

    @model_validator(mode="after")
    def _check_provenance(self) -> CanonicalDocument:
        element_ids = {element.element_id for element in self.elements}
        for element in self.elements:
            if element.document_id != self.document_id:
                raise ValueError(
                    f"element {element.element_id!r} belongs to document "
                    f"{element.document_id!r}, expected {self.document_id!r}"
                )
            if element.page_number > self.page_count:
                raise ValueError(
                    f"element {element.element_id!r} references page "
                    f"{element.page_number}, exceeds page_count {self.page_count}"
                )
            if (
                element.parent_element_id is not None
                and element.parent_element_id not in element_ids
            ):
                raise ValueError(
                    f"element {element.element_id!r} references unknown parent "
                    f"{element.parent_element_id!r}"
                )
        return self


def load_canonical_document(path: str | Path) -> CanonicalDocument:
    """Load and validate a canonical document from a JSON file."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return CanonicalDocument.model_validate(data)
