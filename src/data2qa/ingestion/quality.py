"""Ingestion quality report and structural regression checks (Docling-free).

Operates purely on a validated :class:`CanonicalDocument`, so it is fast and offline. The
report is machine-readable JSON; the regression check is tolerant (presence, counts, and
substrings — never exact character matches), so it fails when a critical warning, procedure,
or table disappears but ignores non-semantic extraction differences.

Warnings, notes, and procedure steps are not distinct Docling labels; they are detected from
content (leading ``WARNING:``/``CAUTION:``/``NOTE:``, numbered steps). Tables are a real
element type. These heuristics are provisional until an ontology exists (DESIGN.md section 7).
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field

from data2qa.canonical import CanonicalDocument, Element

_WARNING_PATTERN = re.compile(r"^\s*(warning|caution|danger)\b", re.IGNORECASE)
_NOTE_PATTERN = re.compile(r"^\s*(note|notice)\b", re.IGNORECASE)
_PROCEDURE_STEP_PATTERN = re.compile(r"^\s*\d+[.)]\s+")


class QualityThresholds(BaseModel):
    """Tunable thresholds for the quality report (kept in config, not source)."""

    model_config = ConfigDict(extra="forbid")

    low_text_density_min_chars: int = 200


def is_warning(text: str) -> bool:
    return bool(_WARNING_PATTERN.match(text))


def is_note(text: str) -> bool:
    return bool(_NOTE_PATTERN.match(text))


def is_procedure_step(element: Element) -> bool:
    return element.element_type == "list_item" or bool(
        _PROCEDURE_STEP_PATTERN.match(element.text)
    )


class DetectedCounts(BaseModel):
    warnings: int = 0
    notes: int = 0
    procedure_steps: int = 0
    tables: int = 0


class ConfidenceSummary(BaseModel):
    min: float
    mean: float
    max: float
    count: int


class QualityReport(BaseModel):
    """Machine-readable summary of one canonical document's extraction quality."""

    model_config = ConfigDict(extra="forbid")

    document_id: str
    declared_pages: int
    represented_pages: int
    elements_by_type: dict[str, int]
    empty_pages: list[int]
    low_text_density_pages: list[int]
    detected: DetectedCounts
    invalid_reading_order: list[str]
    confidence_summary: ConfidenceSummary | None


class ExpectedStructure(BaseModel):
    """Tolerant structural assertions for the golden regression."""

    model_config = ConfigDict(extra="forbid")

    min_pages: int = 1
    min_warnings: int = 0
    min_notes: int = 0
    min_tables: int = 0
    min_procedure_steps: int = 0
    required_element_types: list[str] = Field(default_factory=list)
    required_phrases: list[str] = Field(default_factory=list)
    require_page_transition: bool = False


def _reading_order_issues(elements: list[Element]) -> list[str]:
    orders = [e.reading_order for e in elements]
    issues: list[str] = []
    if any(o < 0 for o in orders):
        issues.append("negative reading_order present")
    duplicates = sorted(o for o, count in Counter(orders).items() if count > 1)
    if duplicates:
        issues.append(f"duplicate reading_order values: {duplicates}")
    if orders and set(orders) != set(range(len(orders))):
        missing = sorted(set(range(len(orders))) - set(orders))
        if missing:
            issues.append(f"non-contiguous reading_order, missing: {missing}")
    return issues


def build_quality_report(
    document: CanonicalDocument, thresholds: QualityThresholds | None = None
) -> QualityReport:
    """Summarise extraction quality for one canonical document."""
    thresholds = thresholds or QualityThresholds()
    elements = document.elements

    represented = sorted({e.page_number for e in elements})
    chars_per_page: dict[int, int] = defaultdict(int)
    for element in elements:
        chars_per_page[element.page_number] += len(element.text)

    all_pages = range(1, document.page_count + 1)
    empty_pages = [p for p in all_pages if p not in represented]
    low_density_pages = [
        p
        for p in all_pages
        if p not in empty_pages and chars_per_page[p] < thresholds.low_text_density_min_chars
    ]

    confidences = [e.confidence for e in elements if e.confidence is not None]
    confidence_summary = None
    if confidences:
        confidence_summary = ConfidenceSummary(
            min=min(confidences),
            mean=sum(confidences) / len(confidences),
            max=max(confidences),
            count=len(confidences),
        )

    return QualityReport(
        document_id=document.document_id,
        declared_pages=document.page_count,
        represented_pages=len(represented),
        elements_by_type=dict(sorted(Counter(e.element_type for e in elements).items())),
        empty_pages=empty_pages,
        low_text_density_pages=low_density_pages,
        detected=DetectedCounts(
            warnings=sum(1 for e in elements if is_warning(e.text)),
            notes=sum(1 for e in elements if is_note(e.text)),
            procedure_steps=sum(1 for e in elements if is_procedure_step(e)),
            tables=sum(1 for e in elements if e.element_type == "table"),
        ),
        invalid_reading_order=_reading_order_issues(elements),
        confidence_summary=confidence_summary,
    )


def check_expected_structure(
    document: CanonicalDocument, expected: ExpectedStructure
) -> list[str]:
    """Return human-readable failure reasons; an empty list means the document passes."""
    report = build_quality_report(document)
    failures: list[str] = []

    if report.declared_pages < expected.min_pages:
        failures.append(f"pages {report.declared_pages} < required {expected.min_pages}")
    if report.detected.warnings < expected.min_warnings:
        failures.append(
            f"warnings {report.detected.warnings} < required {expected.min_warnings}"
        )
    if report.detected.notes < expected.min_notes:
        failures.append(f"notes {report.detected.notes} < required {expected.min_notes}")
    if report.detected.tables < expected.min_tables:
        failures.append(f"tables {report.detected.tables} < required {expected.min_tables}")
    if report.detected.procedure_steps < expected.min_procedure_steps:
        failures.append(
            f"procedure steps {report.detected.procedure_steps} "
            f"< required {expected.min_procedure_steps}"
        )

    present_types = set(report.elements_by_type)
    for element_type in expected.required_element_types:
        if element_type not in present_types:
            failures.append(f"missing required element type: {element_type}")

    haystack = "\n".join(e.text for e in document.elements).lower()
    for phrase in expected.required_phrases:
        if phrase.lower() not in haystack:
            failures.append(f"missing required phrase: {phrase!r}")

    if expected.require_page_transition and report.represented_pages < 2:
        failures.append("expected content across more than one page (page transition)")

    return failures


def load_expected_structure(path: str | Path) -> ExpectedStructure:
    """Load and validate an expected-structure specification from YAML."""
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    return ExpectedStructure.model_validate(data)
