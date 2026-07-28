"""Ingestion pipeline tests driven by a fake converter (no Docling required)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from data2qa.__main__ import main
from data2qa.canonical import load_canonical_document
from data2qa.ingestion.adapter import ExtractedElement, ExtractionResult
from data2qa.ingestion.config import IngestionConfig, OutputCfg
from data2qa.ingestion.pipeline import IngestionError, ingest_document
from data2qa.source_registry import register_source

PDF_BYTES = b"%PDF-1.4 fake manual body\n"


class FakeConverter:
    """Deterministic stand-in for Docling."""

    def convert(self, pdf_path, pipeline) -> ExtractionResult:
        return ExtractionResult(
            extractor_name="fake",
            extractor_version="0.0.0",
            page_count=2,
            elements=[
                ExtractedElement(
                    page_number=1,
                    element_type="title",
                    text="Pump Troubleshooting",
                    heading_path=[],
                    bounding_box=(0.0, 0.0, 10.0, 2.0),
                ),
                ExtractedElement(
                    page_number=2,
                    element_type="text",
                    text="Check the mains supply.",
                    heading_path=["Pump Troubleshooting"],
                    bounding_box=None,
                ),
            ],
            markdown="# Pump Troubleshooting\n\nCheck the mains supply.\n",
        )


class BadPageConverter(FakeConverter):
    """Returns an element whose page exceeds page_count (invalid provenance)."""

    def convert(self, pdf_path, pipeline) -> ExtractionResult:
        result = super().convert(pdf_path, pipeline)
        result.elements[1].page_number = 99
        return result


@pytest.fixture
def registered(tmp_path: Path):
    source_root = tmp_path / "sources"
    source_root.mkdir()
    pdf = source_root / "manual.pdf"
    pdf.write_bytes(PDF_BYTES)
    manifest = tmp_path / "manifest.json"
    record = register_source(pdf, None, manifest)
    config = IngestionConfig(output=OutputCfg(root=str(tmp_path / "out")))
    return {
        "manifest": manifest,
        "document_id": record.document_id,
        "source_root": source_root,
        "config": config,
    }


def _ingest(registered, converter):
    return ingest_document(
        registered["manifest"],
        registered["document_id"],
        registered["source_root"],
        registered["config"],
        converter=converter,
    )


def test_ingest_produces_valid_canonical_and_artifacts(registered) -> None:
    result = _ingest(registered, FakeConverter())
    out = result.output_dir
    for name in (
        "canonical_document.json",
        "document.md",
        "resolved_config.yaml",
        "extraction_report.json",
        "run_manifest.json",
    ):
        assert (out / name).is_file(), name

    document = load_canonical_document(out / "canonical_document.json")
    assert document.document_id == registered["document_id"]
    assert document.extractor_name == "fake"
    assert document.page_count == 2


def test_every_element_has_a_page(registered) -> None:
    result = _ingest(registered, FakeConverter())
    assert all(e.page_number >= 1 for e in result.document.elements)
    assert len(result.document.elements) == 2


def test_original_and_cleaned_text_stay_separate(registered) -> None:
    result = _ingest(registered, FakeConverter())
    assert all(e.cleaned_text is None for e in result.document.elements)
    assert all(e.text for e in result.document.elements)


def test_rerun_is_equivalent(registered) -> None:
    first = _ingest(registered, FakeConverter())
    canonical = first.output_dir / "canonical_document.json"
    before = canonical.read_bytes()
    _ingest(registered, FakeConverter())
    assert canonical.read_bytes() == before


def test_run_manifest_records_provenance(registered) -> None:
    result = _ingest(registered, FakeConverter())
    rm = json.loads((result.output_dir / "run_manifest.json").read_text())
    assert rm["extractor_name"] == "fake"
    assert rm["config_hash"] == registered["config"].config_hash()
    assert rm["source_manifest_hash"]
    assert rm["validation"]["status"] == "passed"


def test_hash_mismatch_fails(registered) -> None:
    (registered["source_root"] / "manual.pdf").write_bytes(b"tampered bytes")
    with pytest.raises(IngestionError):
        _ingest(registered, FakeConverter())


def test_unknown_document_id_fails(registered) -> None:
    with pytest.raises(IngestionError):
        ingest_document(
            registered["manifest"],
            "doc_does_not_exist",
            registered["source_root"],
            registered["config"],
            converter=FakeConverter(),
        )


def test_invalid_provenance_is_rejected(registered) -> None:
    with pytest.raises(IngestionError):
        _ingest(registered, BadPageConverter())


def test_adapter_import_does_not_pull_docling() -> None:
    # Importing the adapter must not import Docling (adapter-boundary requirement).
    import data2qa.ingestion.adapter  # noqa: F401

    assert "docling" not in sys.modules


def test_cli_unknown_document_id_returns_nonzero(registered, tmp_path: Path) -> None:
    config = tmp_path / "cfg.yaml"
    config.write_text(f"output:\n  root: {tmp_path / 'out'}\n")
    rc = main(
        [
            "ingest",
            "--manifest",
            str(registered["manifest"]),
            "--document-id",
            "doc_missing",
            "--source-root",
            str(registered["source_root"]),
            "--config",
            str(config),
        ]
    )
    assert rc == 1
    assert (tmp_path / "out" / "doc_missing" / "ingestion_error.json").is_file()
