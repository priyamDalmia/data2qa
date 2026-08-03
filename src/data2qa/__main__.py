"""data2qa command-line interface."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from pydantic import ValidationError

from data2qa.canonical import load_canonical_document
from data2qa.chunking.config import load_chunk_config
from data2qa.chunking.pipeline import run_chunking
from data2qa.ingestion.config import load_ingestion_config
from data2qa.ingestion.pipeline import IngestionError, ingest_document
from data2qa.ingestion.quality import (
    build_quality_report,
    check_expected_structure,
    load_expected_structure,
)
from data2qa.generation.adapter import build_generator
from data2qa.generation.config import load_generation_config
from data2qa.generation.pipeline import run_direct_generation
from data2qa.qa.config import load_qa_config
from data2qa.qa.pipeline import run_qa_validation
from data2qa.source_registry import (
    load_manifest,
    manifest_content_hash,
    register_source,
)
from data2qa.utils import setup_logging

DEFAULT_INGESTION_CONFIG = "configs/ingestion/default.yaml"
DEFAULT_CHUNK_CONFIG = "configs/chunking/default.yaml"
DEFAULT_QA_CONFIG = "configs/qa/default.yaml"
DEFAULT_GENERATION_CONFIG = "configs/generation/direct.yaml"

_LOAD_ERRORS = (ValidationError, ValueError, OSError, json.JSONDecodeError)


def _validate_fixture(path: str) -> int:
    try:
        document = load_canonical_document(path)
    except _LOAD_ERRORS as error:
        print(f"Error validating {path}: {error}", file=sys.stderr)
        return 1

    print(f"Document ID: {document.document_id}")
    print(f"Element count: {len(document.elements)}")
    print(f"Page count: {document.page_count}")
    return 0


def _register_source(path: str, metadata: str | None, manifest: str) -> int:
    try:
        record = register_source(path, metadata, manifest)
    except (FileNotFoundError, *_LOAD_ERRORS) as error:
        print(f"Error registering {path}: {error}", file=sys.stderr)
        return 1

    print(f"Registered document ID: {record.document_id}")
    print(f"Manifest: {manifest}")
    return 0


def _validate_manifest(path: str) -> int:
    try:
        manifest = load_manifest(path)
    except _LOAD_ERRORS as error:
        print(f"Error validating {path}: {error}", file=sys.stderr)
        return 1

    print(f"Schema version: {manifest.schema_version}")
    print(f"Source (document) count: {len(manifest.sources)}")
    print(f"Manifest hash: {manifest_content_hash(manifest)}")
    return 0


def _ingest(manifest: str, document_id: str, source_root: str, config_path: str) -> int:
    try:
        config = load_ingestion_config(config_path)
        result = ingest_document(manifest, document_id, source_root, config)
    except (IngestionError, *_LOAD_ERRORS) as error:
        _write_ingestion_diagnostic(config_path, document_id, error)
        print(f"Error ingesting {document_id}: {error}", file=sys.stderr)
        return 1

    print(f"Document ID: {result.document.document_id}")
    print(f"Element count: {len(result.document.elements)}")
    print(f"Page count: {result.document.page_count}")
    print(f"Output: {result.output_dir}")
    return 0


def _quality_report(path: str, out: str | None, config_path: str, expected: str | None) -> int:
    try:
        document = load_canonical_document(path)
        thresholds = load_ingestion_config(config_path).quality
    except _LOAD_ERRORS as error:
        print(f"Error reading {path}: {error}", file=sys.stderr)
        return 1

    report = build_quality_report(document, thresholds)
    text = json.dumps(report.model_dump(mode="json"), indent=2, ensure_ascii=False, sort_keys=True)
    if out:
        out_path = Path(out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(text + "\n", encoding="utf-8")
        print(f"Wrote quality report: {out}")
    else:
        print(text)

    if not expected:
        return 0

    try:
        spec = load_expected_structure(expected)
    except _LOAD_ERRORS as error:
        print(f"Error reading {expected}: {error}", file=sys.stderr)
        return 1

    failures = check_expected_structure(document, spec)
    if failures:
        print("Quality gate FAILED:", file=sys.stderr)
        for failure in failures:
            print(f"  - {failure}", file=sys.stderr)
        return 1
    print("Quality gate passed.")
    return 0


def _chunk(canonical_path: str, out: str, config_path: str) -> int:
    try:
        config = load_chunk_config(config_path)
        result = run_chunking(canonical_path, config, out)
    except _LOAD_ERRORS as error:
        print(f"Error chunking {canonical_path}: {error}", file=sys.stderr)
        return 1

    print(f"Chunk count: {len(result.chunks)}")
    print(f"Output: {result.output_dir}")
    return 0


def _qa_validate(canonical: str, chunks: str, qa: str, out: str, config_path: str) -> int:
    try:
        config = load_qa_config(config_path)
        result = run_qa_validation(canonical, chunks, qa, config, out)
    except _LOAD_ERRORS as error:
        print(f"Error validating QA records: {error}", file=sys.stderr)
        return 1

    print(f"QA count: {len(result.records)}")
    print(f"Output: {result.output_dir}")
    if not result.ok:
        print("QA validation FAILED:", file=sys.stderr)
        for qa_id, failures in sorted(result.report.items()):
            for failure in failures:
                print(f"  - {qa_id}: {failure}", file=sys.stderr)
        return 1
    print("QA validation passed.")
    return 0


def _generate_direct(canonical: str, chunks: str, out: str, config_path: str, limit: int | None) -> int:
    try:
        config = load_generation_config(config_path)
        if limit is not None:
            config = config.model_copy(update={"max_candidates": limit})
        generator = build_generator(config)
        result = run_direct_generation(canonical, chunks, config, generator, out)
    except _LOAD_ERRORS as error:
        print(f"Error generating QA records: {error}", file=sys.stderr)
        return 1

    print(f"Accepted: {len(result.accepted)}")
    print(f"Rejected: {len(result.rejected)}")
    print(f"Output: {result.output_dir}")
    return 0


def _write_ingestion_diagnostic(config_path: str, document_id: str, error: Exception) -> None:
    """Best-effort diagnostic report so a failed run leaves an inspectable artifact."""
    try:
        root = load_ingestion_config(config_path).output.root
    except _LOAD_ERRORS:
        return
    out_dir = Path(root) / document_id
    out_dir.mkdir(parents=True, exist_ok=True)
    report = {
        "document_id": document_id,
        "status": "failed",
        "error_type": type(error).__name__,
        "error": str(error),
    }
    (out_dir / "ingestion_error.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def main(argv: list[str] | None = None) -> int:
    setup_logging()

    parser = argparse.ArgumentParser(prog="data2qa")
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate = subparsers.add_parser(
        "validate-fixture",
        help="Validate a canonical document JSON and print a summary of its contents.",
    )
    validate.add_argument("path", help="Path to the canonical document JSON file.")

    register = subparsers.add_parser(
        "register-source",
        help="Hash a local source file and register it into a source manifest.",
    )
    register.add_argument("path", help="Path to the local source file to register.")
    register.add_argument("--metadata", help="Path to a JSON file of declared source metadata.")
    register.add_argument(
        "--manifest", required=True, help="Path to the source manifest to create or update."
    )

    validate_manifest = subparsers.add_parser(
        "validate-manifest",
        help="Validate a source manifest and print its source count and content hash.",
    )
    validate_manifest.add_argument("path", help="Path to the source manifest JSON file.")

    ingest = subparsers.add_parser(
        "ingest",
        help="Convert one registered manual into a canonical document via Docling.",
    )
    ingest.add_argument("--manifest", required=True, help="Path to the source manifest.")
    ingest.add_argument("--document-id", required=True, help="Registered document id to ingest.")
    ingest.add_argument(
        "--source-root",
        required=True,
        help="Directory containing the source file (resolved by its registered filename).",
    )
    ingest.add_argument(
        "--config",
        default=DEFAULT_INGESTION_CONFIG,
        help="Path to the ingestion configuration YAML.",
    )

    chunk = subparsers.add_parser(
        "chunk",
        help="Chunk a canonical document into deterministic corpus chunks (JSONL).",
    )
    chunk.add_argument("path", help="Path to the canonical document JSON file.")
    chunk.add_argument("--out", required=True, help="Output directory for chunk artifacts.")
    chunk.add_argument(
        "--config",
        default=DEFAULT_CHUNK_CONFIG,
        help="Path to the chunking configuration YAML.",
    )

    qa_validate = subparsers.add_parser(
        "qa-validate",
        help="Validate hand-authored QA records against a corpus and export them to JSONL.",
    )
    qa_validate.add_argument(
        "--canonical", required=True, help="Path to the canonical document JSON file."
    )
    qa_validate.add_argument(
        "--chunks", required=True, help="Path to the corpus chunks.jsonl for that document."
    )
    qa_validate.add_argument(
        "--qa", required=True, help="Path to a directory of QA JSON files or a QA JSONL file."
    )
    qa_validate.add_argument("--out", required=True, help="Output directory for QA artifacts.")
    qa_validate.add_argument(
        "--config",
        default=DEFAULT_QA_CONFIG,
        help="Path to the QA configuration YAML.",
    )

    generate = subparsers.add_parser(
        "generate-direct",
        help="Generate a direct-baseline QA dataset (Method A) from a corpus via an LLM.",
    )
    generate.add_argument(
        "--canonical", required=True, help="Path to the canonical document JSON file."
    )
    generate.add_argument(
        "--chunks", required=True, help="Path to the corpus chunks.jsonl for that document."
    )
    generate.add_argument("--out", required=True, help="Output directory for generation artifacts.")
    generate.add_argument(
        "--config",
        default=DEFAULT_GENERATION_CONFIG,
        help="Path to the direct-generation configuration YAML.",
    )
    generate.add_argument(
        "--limit", type=int, help="Override max_candidates for this run (small smoke runs)."
    )

    quality = subparsers.add_parser(
        "quality-report",
        help="Build a quality report for a canonical document (optionally check a spec).",
    )
    quality.add_argument("path", help="Path to the canonical document JSON file.")
    quality.add_argument("--out", help="Write the report JSON here instead of stdout.")
    quality.add_argument(
        "--config",
        default=DEFAULT_INGESTION_CONFIG,
        help="Path to the ingestion configuration YAML (for quality thresholds).",
    )
    quality.add_argument(
        "--expected",
        help="Path to an expected-structure YAML; non-zero exit if the check fails.",
    )

    args = parser.parse_args(argv)

    if args.command == "validate-fixture":
        return _validate_fixture(args.path)
    if args.command == "register-source":
        return _register_source(args.path, args.metadata, args.manifest)
    if args.command == "validate-manifest":
        return _validate_manifest(args.path)
    if args.command == "ingest":
        return _ingest(args.manifest, args.document_id, args.source_root, args.config)
    if args.command == "chunk":
        return _chunk(args.path, args.out, args.config)
    if args.command == "qa-validate":
        return _qa_validate(args.canonical, args.chunks, args.qa, args.out, args.config)
    if args.command == "generate-direct":
        return _generate_direct(args.canonical, args.chunks, args.out, args.config, args.limit)
    if args.command == "quality-report":
        return _quality_report(args.path, args.out, args.config, args.expected)

    parser.error(f"Unknown command. {args.command} is not a valid command.")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
