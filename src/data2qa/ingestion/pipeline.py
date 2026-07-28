"""Single-manual ingestion pipeline.

Resolves a registered source by ``document_id`` (locating the file under a source root
and verifying its content hash), converts it via a :class:`SourceConverter`, builds and
validates a :class:`CanonicalDocument`, and writes the run's artifacts:

    canonical_document.json  -- validated canonical output
    document.md              -- human-readable Markdown
    resolved_config.yaml     -- the fully resolved run configuration
    extraction_report.json   -- element/page counts and type breakdown
    run_manifest.json        -- reproducibility record (commit, hashes, seed, location)
"""

from __future__ import annotations

import json
import logging
import subprocess
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import yaml

from data2qa.canonical import BoundingBox, CanonicalDocument, Element
from data2qa.ids import element_id, sha256_file
from data2qa.ingestion.adapter import DoclingConverter, ExtractionResult, SourceConverter
from data2qa.ingestion.config import IngestionConfig
from data2qa.ingestion.quality import QualityReport, build_quality_report
from data2qa.source_registry import (
    SourceDocument,
    SourceManifest,
    load_manifest,
    manifest_content_hash,
)

log = logging.getLogger(__name__)


class IngestionError(RuntimeError):
    """Raised when a document cannot be ingested (surfaced as a diagnostic + non-zero exit)."""


@dataclass
class IngestResult:
    document: CanonicalDocument
    output_dir: Path
    report: dict
    run_manifest: dict


def ingest_document(
    manifest_path: str | Path,
    document_id: str,
    source_root: str | Path,
    config: IngestionConfig,
    converter: SourceConverter | None = None,
) -> IngestResult:
    """Ingest one registered manual into a validated canonical document + run artifacts."""
    converter = converter or DoclingConverter()

    manifest = load_manifest(manifest_path)
    record = _find_record(manifest, document_id)

    pdf_path = Path(source_root) / record.source_filename
    if not pdf_path.is_file():
        raise IngestionError(
            f"source file {record.source_filename!r} not found under {source_root!r}"
        )
    actual_hash = sha256_file(pdf_path)
    if actual_hash != record.source_hash:
        raise IngestionError(
            f"source hash mismatch for {document_id}: manifest {record.source_hash} "
            f"!= file {actual_hash}"
        )

    log.info("converting %s (%s)", record.source_filename, document_id)
    extraction = converter.convert(pdf_path, config.pipeline)

    try:
        document = _build_canonical(record, extraction, config)
    except Exception as error:  # validation or mapping failure
        raise IngestionError(f"canonical validation failed for {document_id}: {error}") from error

    output_dir = Path(config.output.root) / document_id
    report = _extraction_report(document, extraction, config)
    quality = build_quality_report(document, config.quality)
    run_manifest = _run_manifest(record, extraction, config, manifest, output_dir)

    _write_outputs(output_dir, document, extraction, config, report, quality, run_manifest)
    log.info("wrote ingestion outputs to %s", output_dir)
    return IngestResult(document, output_dir, report, run_manifest)


def _find_record(manifest: SourceManifest, document_id: str) -> SourceDocument:
    for record in manifest.sources:
        if record.document_id == document_id:
            return record
    raise IngestionError(f"document_id {document_id!r} is not in the manifest")


def _build_canonical(
    record: SourceDocument, extraction: ExtractionResult, config: IngestionConfig
) -> CanonicalDocument:
    elements = []
    for order, item in enumerate(extraction.elements):
        bbox = None
        if item.bounding_box is not None:
            x0, y0, x1, y1 = item.bounding_box
            bbox = BoundingBox(x0=x0, y0=y0, x1=x1, y1=y1)
        elements.append(
            Element(
                element_id=element_id(record.document_id, order, item.text),
                document_id=record.document_id,
                page_number=item.page_number,
                element_type=item.element_type,
                text=item.text,
                cleaned_text=None,
                heading_path=item.heading_path,
                reading_order=order,
                parent_element_id=None,
                bounding_box=bbox,
                confidence=item.confidence,
            )
        )

    return CanonicalDocument(
        document_id=record.document_id,
        source_filename=record.source_filename,
        source_hash=record.source_hash,
        language=record.language or "und",
        page_count=extraction.page_count,
        extractor_name=extraction.extractor_name,
        extractor_version=extraction.extractor_version,
        extraction_config_hash=config.config_hash(),
        product_family=record.product_family,
        product_model=record.product_model,
        manufacturer=record.manufacturer,
        document_version=record.document_version,
        licence=record.licence_name,
        elements=elements,
    )


def _extraction_report(
    document: CanonicalDocument, extraction: ExtractionResult, config: IngestionConfig
) -> dict:
    per_page = Counter(e.page_number for e in document.elements)
    per_type = Counter(e.element_type for e in document.elements)
    return {
        "document_id": document.document_id,
        "page_count": document.page_count,
        "element_count": len(document.elements),
        "ocr_enabled": config.pipeline.do_ocr,
        "elements_per_page": {str(k): v for k, v in sorted(per_page.items())},
        "element_type_counts": dict(sorted(per_type.items())),
    }


def _run_manifest(
    record: SourceDocument,
    extraction: ExtractionResult,
    config: IngestionConfig,
    manifest: SourceManifest,
    output_dir: Path,
) -> dict:
    return {
        "document_id": record.document_id,
        "code_commit": _git_commit(),
        "config_hash": config.config_hash(),
        "source_manifest_hash": manifest_content_hash(manifest),
        "source_hash": record.source_hash,
        "extractor_name": extraction.extractor_name,
        "extractor_version": extraction.extractor_version,
        "seed": config.seed,
        "output_location": str(output_dir),
        "validation": {
            "status": "passed",
            "element_count": len(extraction.elements),
            "page_count": extraction.page_count,
        },
    }


def _write_outputs(
    output_dir: Path,
    document: CanonicalDocument,
    extraction: ExtractionResult,
    config: IngestionConfig,
    report: dict,
    quality: QualityReport,
    run_manifest: dict,
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    _write_json(output_dir / "canonical_document.json", document.model_dump(mode="json"))
    (output_dir / "document.md").write_text(extraction.markdown, encoding="utf-8")
    (output_dir / "resolved_config.yaml").write_text(
        yaml.safe_dump(config.resolved(), sort_keys=True), encoding="utf-8"
    )
    _write_json(output_dir / "extraction_report.json", report)
    _write_json(output_dir / "quality_report.json", quality.model_dump(mode="json"))
    _write_json(output_dir / "run_manifest.json", run_manifest)


def _write_json(path: Path, payload: dict) -> None:
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _git_commit() -> str:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        )
        return result.stdout.strip()
    except (subprocess.CalledProcessError, OSError):
        return "unknown"
