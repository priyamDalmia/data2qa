"""Tests for the canonical model, provenance invariants, and deterministic IDs."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from data2qa.canonical import CanonicalDocument, load_canonical_document
from data2qa.ids import chunk_id, document_id, element_id

FIXTURE = Path("tests/fixtures/golden/canonical_document.json")


@pytest.fixture
def fixture_data() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_valid_fixture_loads() -> None:
    document = load_canonical_document(FIXTURE)
    assert document.document_id == "doc_demo_pump_manual"
    assert len(document.elements) == 6
    assert document.page_count == 2


def test_invalid_page_reference(fixture_data: dict) -> None:
    fixture_data["elements"][0]["page_number"] = fixture_data["page_count"] + 1
    with pytest.raises(ValidationError):
        CanonicalDocument.model_validate(fixture_data)


def test_element_document_id_mismatch(fixture_data: dict) -> None:
    fixture_data["elements"][0]["document_id"] = "doc_some_other_document"
    with pytest.raises(ValidationError):
        CanonicalDocument.model_validate(fixture_data)


def test_unknown_parent_reference(fixture_data: dict) -> None:
    fixture_data["elements"][2]["parent_element_id"] = "el_missing"
    with pytest.raises(ValidationError):
        CanonicalDocument.model_validate(fixture_data)


def test_deterministic_ids() -> None:
    source_hash = "a" * 64
    # Identical inputs -> identical outputs across calls.
    assert document_id(source_hash) == document_id(source_hash)
    assert element_id("doc_x", 3, "hello") == element_id("doc_x", 3, "hello")
    assert chunk_id("doc_x", 7) == chunk_id("doc_x", 7)

    # Differing inputs -> differing outputs.
    assert document_id(source_hash) != document_id("b" * 64)
    assert element_id("doc_x", 3, "hello") != element_id("doc_x", 3, "world")
    assert element_id("doc_x", 3, "hello") != element_id("doc_x", 4, "hello")
    assert chunk_id("doc_x", 7) != chunk_id("doc_x", 8)


def test_derived_ids_have_expected_shape() -> None:
    assert document_id("a" * 64) == "doc_aaaaaaaaaaaaaaaa"
    assert chunk_id("doc_x", 7) == "doc_x::c0007"
    assert element_id("doc_x", 3, "hello").startswith("doc_x::e0003_")
