"""Tests for the source registry: hashing, deterministic IDs, and manifest behaviour."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from data2qa import ids
from data2qa.__main__ import main
from data2qa.source_registry import (
    RedistributionStatus,
    SourceManifest,
    build_source_document,
    load_manifest,
    manifest_content_hash,
    register_source,
    save_manifest,
    upsert_source,
)

PDF_A = b"%PDF-1.4 fake manual content A\n"
PDF_B = b"%PDF-1.4 different manual content B\n"


def _write(path: Path, data: bytes) -> Path:
    path.write_bytes(data)
    return path


def test_sha256_file_matches_hashlib(tmp_path: Path) -> None:
    path = _write(tmp_path / "a.pdf", PDF_A)
    assert ids.sha256_file(path) == hashlib.sha256(PDF_A).hexdigest()


def test_document_id_is_content_derived_16_hex(tmp_path: Path) -> None:
    path = _write(tmp_path / "a.pdf", PDF_A)
    record = build_source_document(path)
    assert record.document_id == "doc_" + hashlib.sha256(PDF_A).hexdigest()[:16]


def test_metadata_does_not_change_id(tmp_path: Path) -> None:
    path = _write(tmp_path / "a.pdf", PDF_A)
    bare = build_source_document(path)
    annotated = build_source_document(
        path, {"manufacturer": "Example", "source_access": "private"}
    )
    assert bare.document_id == annotated.document_id


def test_different_bytes_same_filename_differ(tmp_path: Path) -> None:
    path = _write(tmp_path / "same.pdf", PDF_A)
    first = build_source_document(path)
    _write(path, PDF_B)
    second = build_source_document(path)
    assert first.document_id != second.document_id


def test_register_is_idempotent(tmp_path: Path) -> None:
    path = _write(tmp_path / "a.pdf", PDF_A)
    manifest = tmp_path / "manifest.json"
    register_source(path, None, manifest)
    first_bytes = manifest.read_bytes()
    register_source(path, None, manifest)
    assert manifest.read_bytes() == first_bytes
    assert len(load_manifest(manifest).sources) == 1


def test_manifest_serialisation_is_order_independent(tmp_path: Path) -> None:
    record_a = build_source_document(_write(tmp_path / "a.pdf", PDF_A))
    record_b = build_source_document(_write(tmp_path / "b.pdf", PDF_B))
    m1 = upsert_source(upsert_source(SourceManifest(), record_a), record_b)
    m2 = upsert_source(upsert_source(SourceManifest(), record_b), record_a)
    assert manifest_content_hash(m1) == manifest_content_hash(m2)

    out1 = tmp_path / "1.json"
    out2 = tmp_path / "2.json"
    save_manifest(m1, out1)
    save_manifest(m2, out2)
    assert out1.read_bytes() == out2.read_bytes()


def test_registered_at_excluded_from_hash(tmp_path: Path) -> None:
    record = build_source_document(_write(tmp_path / "a.pdf", PDF_A))
    without = upsert_source(SourceManifest(), record)
    with_ts = upsert_source(
        SourceManifest(), record.model_copy(update={"registered_at": "2026-07-27T00:00:00Z"})
    )
    assert manifest_content_hash(without) == manifest_content_hash(with_ts)


def test_no_raw_path_in_manifest(tmp_path: Path) -> None:
    nested = tmp_path / "deep" / "nested"
    nested.mkdir(parents=True)
    path = _write(nested / "secret.pdf", PDF_A)
    manifest = tmp_path / "manifest.json"
    register_source(path, None, manifest)
    text = manifest.read_text()
    assert str(nested) not in text
    assert "secret.pdf" in text  # basename is allowed, full path is not


def test_reject_missing_file(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        build_source_document(tmp_path / "nope.pdf")


def test_reject_unsupported_extension(tmp_path: Path) -> None:
    path = _write(tmp_path / "a.txt", PDF_A)
    with pytest.raises(ValueError):
        build_source_document(path)


def test_rights_enum_rejects_invalid_value(tmp_path: Path) -> None:
    path = _write(tmp_path / "a.pdf", PDF_A)
    with pytest.raises(ValidationError):
        build_source_document(path, {"redistribution_status": "sure-why-not"})


def test_rights_enum_accepts_unknown(tmp_path: Path) -> None:
    path = _write(tmp_path / "a.pdf", PDF_A)
    record = build_source_document(path, {"redistribution_status": "unknown"})
    assert record.redistribution_status is RedistributionStatus.UNKNOWN


def test_cli_register_then_validate(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    source = _write(tmp_path / "demo.pdf", PDF_A)
    metadata = tmp_path / "meta.json"
    metadata.write_text(json.dumps({"manufacturer": "Example", "source_access": "private"}))
    manifest = tmp_path / "out" / "manifest.json"

    rc = main(
        ["register-source", str(source), "--metadata", str(metadata), "--manifest", str(manifest)]
    )
    assert rc == 0
    assert manifest.is_file()

    rc = main(["validate-manifest", str(manifest)])
    assert rc == 0
    out = capsys.readouterr().out.lower()
    assert "source (document) count" in out
    assert "manifest hash" in out
