"""Quality gate tests: always-on checker logic, plus opt-in fixture/Docling tiers."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from data2qa.canonical import CanonicalDocument, Element, load_canonical_document
from data2qa.ingestion.config import OutputCfg, load_ingestion_config
from data2qa.ingestion.pipeline import ingest_document
from data2qa.ingestion.quality import (
    ExpectedStructure,
    build_quality_report,
    check_expected_structure,
    load_expected_structure,
)
from data2qa.source_registry import register_source

SPEC_PATH = Path("tests/fixtures/quality/expected_structure.yaml")
PRIVATE = Path("tests/fixtures/private")
GOLDEN_CANONICAL = PRIVATE / "golden_canonical_document.json"
GOLDEN_PDF = PRIVATE / "golden_manual.pdf"
RUN_DOCLING = os.environ.get("RUN_DOCLING") == "1"


# --------------------------------------------------------------------------------------
# Helpers to build in-memory canonical documents for the always-on tier.
# --------------------------------------------------------------------------------------
def _element(order: int, page: int, etype: str, text: str) -> Element:
    return Element(
        element_id=f"el_{order}",
        document_id="doc_test",
        page_number=page,
        element_type=etype,
        text=text,
        reading_order=order,
        confidence=1.0,
    )


def _document(elements: list[Element], page_count: int = 2) -> CanonicalDocument:
    return CanonicalDocument(
        document_id="doc_test",
        source_filename="golden.pdf",
        source_hash="a" * 64,
        language="en",
        page_count=page_count,
        extractor_name="fake",
        extractor_version="0.0.0",
        extraction_config_hash="b" * 64,
        elements=elements,
    )


def _good_elements() -> list[Element]:
    return [
        _element(0, 1, "title", "Pump Troubleshooting"),
        _element(1, 1, "section_header", "Motor does not start"),
        _element(2, 1, "text", "WARNING: Disconnect and isolate the power supply."),
        _element(3, 1, "text", "NOTE: Wear insulated gloves during inspection."),
        _element(4, 2, "table", "| Symptom | Cause |\n| No start | No power |"),
        _element(5, 2, "list_item", "1. Verify the mains connection."),
        _element(6, 2, "list_item", "2. Reconnect the power supply."),
        _element(7, 2, "list_item", "3. Restart the motor."),
    ]


def _spec() -> ExpectedStructure:
    return ExpectedStructure(
        min_pages=2,
        min_warnings=1,
        min_notes=1,
        min_tables=1,
        min_procedure_steps=3,
        required_element_types=["title", "section_header", "table"],
        require_page_transition=True,
    )


# --------------------------------------------------------------------------------------
# Always-on tier: checker logic (no external fixtures required).
# --------------------------------------------------------------------------------------
def test_quality_report_fields() -> None:
    report = build_quality_report(_document(_good_elements()))
    assert report.declared_pages == 2
    assert report.represented_pages == 2
    assert report.detected.warnings == 1
    assert report.detected.notes == 1
    assert report.detected.tables == 1
    assert report.detected.procedure_steps == 3
    assert report.invalid_reading_order == []
    assert report.confidence_summary is not None


def test_quality_report_is_json_serialisable() -> None:
    report = build_quality_report(_document(_good_elements()))
    json.dumps(report.model_dump(mode="json"))  # must not raise


def test_expected_structure_passes_on_good_document() -> None:
    assert check_expected_structure(_document(_good_elements()), _spec()) == []


def test_removing_warning_fails() -> None:
    elements = [e for e in _good_elements() if not e.text.startswith("WARNING")]
    failures = check_expected_structure(_document(elements), _spec())
    assert any("warning" in f.lower() for f in failures)


def test_removing_table_fails() -> None:
    elements = [e for e in _good_elements() if e.element_type != "table"]
    failures = check_expected_structure(_document(elements), _spec())
    assert any("table" in f.lower() for f in failures)


def test_removing_procedure_step_fails() -> None:
    elements = _good_elements()[:-1]  # drop the last numbered step
    failures = check_expected_structure(_document(elements), _spec())
    assert any("procedure" in f.lower() for f in failures)


def test_missing_required_phrase_fails() -> None:
    spec = _spec().model_copy(update={"required_phrases": ["torque to 42 Nm"]})
    failures = check_expected_structure(_document(_good_elements()), spec)
    assert any("phrase" in f.lower() for f in failures)


def test_empty_and_low_density_pages_flagged() -> None:
    elements = [
        _element(0, 1, "title", "T" * 300),
        _element(1, 2, "text", "short"),
    ]
    report = build_quality_report(_document(elements, page_count=3))
    assert 3 in report.empty_pages  # page 3 has no elements
    assert 2 in report.low_text_density_pages  # page 2 is under the char threshold


def test_invalid_reading_order_detected() -> None:
    elements = _good_elements()
    elements[1] = _element(0, 1, "section_header", "Duplicate order")  # duplicate order 0
    report = build_quality_report(_document(elements))
    assert report.invalid_reading_order


# --------------------------------------------------------------------------------------
# Fixture-backed tier: runs against the user-provided hand-authored canonical (may fail
# until it is promoted to gold). Skips cleanly when the fixture is absent.
# --------------------------------------------------------------------------------------
@pytest.mark.skipif(not GOLDEN_CANONICAL.is_file(), reason="provided golden canonical absent")
def test_provided_golden_canonical_matches_spec() -> None:
    document = load_canonical_document(GOLDEN_CANONICAL)
    spec = load_expected_structure(SPEC_PATH)
    failures = check_expected_structure(document, spec)
    assert failures == [], f"golden canonical failed quality gate: {failures}"


# --------------------------------------------------------------------------------------
# Opt-in Docling regression tier (exit gate): real extraction of the golden PDF.
# --------------------------------------------------------------------------------------
@pytest.mark.skipif(
    not (RUN_DOCLING and GOLDEN_PDF.is_file()),
    reason="set RUN_DOCLING=1 and provide the golden PDF to run the Docling regression",
)
def test_golden_regression_via_docling(tmp_path: Path) -> None:
    manifest = tmp_path / "manifest.json"
    record = register_source(GOLDEN_PDF, None, manifest)
    config = load_ingestion_config("configs/ingestion/default.yaml").model_copy(
        update={"output": OutputCfg(root=str(tmp_path / "out"))}
    )
    result = ingest_document(manifest, record.document_id, GOLDEN_PDF.parent, config)
    spec = load_expected_structure(SPEC_PATH)
    assert check_expected_structure(result.document, spec) == []
