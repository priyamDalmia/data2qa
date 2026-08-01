"""Structure-aware chunking tests: preservation invariants, determinism, and schema."""

from __future__ import annotations

import json
from pathlib import Path

from data2qa.canonical import CanonicalDocument, Element
from data2qa.chunking.chunker import chunk_document
from data2qa.chunking.config import ChunkConfig
from data2qa.chunking.models import CorpusChunk, corpus_chunk_json_schema
from data2qa.chunking.pipeline import run_chunking

FIXTURE = Path("tests/fixtures/chunking/canonical_document.json")
SCHEMA_FILE = Path("schemas/corpus_chunk.schema.json")


def _element(order: int, page: int, etype: str, text: str, heading_path=None) -> Element:
    return Element(
        element_id=f"el_{order}",
        document_id="doc_test",
        page_number=page,
        element_type=etype,
        text=text,
        heading_path=heading_path or [],
        reading_order=order,
        confidence=1.0,
    )


def _document(elements: list[Element], page_count: int = 2) -> CanonicalDocument:
    return CanonicalDocument(
        document_id="doc_test",
        source_filename="x.pdf",
        source_hash="a" * 64,
        language="en",
        page_count=page_count,
        extractor_name="fake",
        extractor_version="0.0.0",
        extraction_config_hash="b" * 64,
        elements=elements,
    )


def _config(**kwargs) -> ChunkConfig:
    return ChunkConfig(**kwargs)


# --------------------------------------------------------------------------------------
# Preservation invariants (in-code documents).
# --------------------------------------------------------------------------------------
def test_procedure_kept_in_order_and_atomic() -> None:
    elements = [
        _element(0, 1, "section_header", "Restart procedure"),
        _element(1, 1, "list_item", "1. First step."),
        _element(2, 1, "list_item", "2. Second step."),
        _element(3, 1, "list_item", "3. Third step."),
        _element(4, 1, "list_item", "4. Fourth step."),
    ]
    # Tiny target must NOT split the procedure.
    chunks = chunk_document(_document(elements), _config(target_tokens=2))
    procedure = [c for c in chunks if c.kind == "procedure"]
    assert len(procedure) == 1
    steps = [eid for eid in procedure[0].element_ids if eid in {"el_1", "el_2", "el_3", "el_4"}]
    assert steps == ["el_1", "el_2", "el_3", "el_4"]


def test_warning_kept_with_procedure() -> None:
    elements = [
        _element(0, 1, "warning", "WARNING: Isolate power first."),
        _element(1, 1, "list_item", "1. Do the thing."),
        _element(2, 1, "list_item", "2. Do the next thing."),
    ]
    chunks = chunk_document(_document(elements), _config())
    procedure = [c for c in chunks if c.kind == "procedure"]
    assert len(procedure) == 1
    assert "el_0" in procedure[0].element_ids  # the warning travels with the procedure


def test_table_kept_atomic_with_headers() -> None:
    table_text = "| Symptom | Cause |\n| --- | --- |\n| No start | No power |"
    elements = [
        _element(0, 1, "section_header", "Troubleshooting"),
        _element(1, 1, "table", table_text),
    ]
    chunks = chunk_document(_document(elements), _config())
    table = [c for c in chunks if c.kind == "table"]
    assert len(table) == 1
    assert "el_1" in table[0].element_ids
    assert "| Symptom | Cause |" in table[0].text


def test_heading_kept_with_content() -> None:
    elements = [
        _element(0, 1, "section_header", "Overview"),
        _element(1, 1, "paragraph", "This pump moves fluid."),
    ]
    chunks = chunk_document(_document(elements), _config())
    assert len(chunks) == 1
    assert chunks[0].element_ids == ["el_0", "el_1"]


def test_no_cross_section_merge() -> None:
    elements = [
        _element(0, 1, "section_header", "Section A"),
        _element(1, 1, "paragraph", "Body of A."),
        _element(2, 1, "section_header", "Section B"),
        _element(3, 1, "paragraph", "Body of B."),
    ]
    chunks = chunk_document(_document(elements), _config(target_tokens=500))
    assert len(chunks) == 2
    assert chunks[0].element_ids == ["el_0", "el_1"]
    assert chunks[1].element_ids == ["el_2", "el_3"]


def test_page_range_and_order_preserved() -> None:
    elements = [
        _element(0, 1, "section_header", "Spanning"),
        _element(1, 1, "paragraph", "On page one."),
        _element(2, 2, "paragraph", "Continues on page two."),
    ]
    chunks = chunk_document(_document(elements), _config(target_tokens=500))
    assert len(chunks) == 1
    assert chunks[0].page_start == 1
    assert chunks[0].page_end == 2
    assert chunks[0].element_ids == ["el_0", "el_1", "el_2"]


# --------------------------------------------------------------------------------------
# Determinism, versioning, and schema.
# --------------------------------------------------------------------------------------
def test_chunking_is_deterministic() -> None:
    document = _document(
        [
            _element(0, 1, "section_header", "S"),
            _element(1, 1, "paragraph", "content here"),
            _element(2, 1, "list_item", "1. step one"),
            _element(3, 1, "list_item", "2. step two"),
        ]
    )
    first = [c.model_dump(mode="json") for c in chunk_document(document, _config())]
    second = [c.model_dump(mode="json") for c in chunk_document(document, _config())]
    assert first == second
    assert first[0]["chunk_id"] == "doc_test::c0000"


def test_config_version_is_stamped() -> None:
    config = _config(version="chunk_test_v9")
    chunks = chunk_document(_document([_element(0, 1, "paragraph", "hello world")]), config)
    assert all(c.chunk_config_version == "chunk_test_v9" for c in chunks)


def test_committed_schema_is_current() -> None:
    committed = json.loads(SCHEMA_FILE.read_text(encoding="utf-8"))
    assert committed == corpus_chunk_json_schema()


# --------------------------------------------------------------------------------------
# End-to-end over the committed golden canonical fixture.
# --------------------------------------------------------------------------------------
def test_golden_fixture_preserves_all_provenance(tmp_path: Path) -> None:
    result = run_chunking(FIXTURE, _config(), tmp_path / "out")
    chunks = result.chunks

    kinds = {c.kind for c in chunks}
    assert "procedure" in kinds
    assert "table" in kinds

    # Every element appears exactly once across all chunks (no loss, no duplication).
    all_ids = [eid for c in chunks for eid in c.element_ids]
    document = CanonicalDocument.model_validate_json(FIXTURE.read_text(encoding="utf-8"))
    assert sorted(all_ids) == sorted(e.element_id for e in document.elements)
    assert len(all_ids) == len(set(all_ids))

    # The four procedure steps stay together and ordered.
    procedure = next(c for c in chunks if c.kind == "procedure")
    steps = [eid for eid in procedure.element_ids if eid.startswith("el_step_")]
    assert steps == ["el_step_1", "el_step_2", "el_step_3", "el_step_4"]

    # The warning survives extraction into some chunk.
    assert any("el_warning" in c.element_ids for c in chunks)


def test_jsonl_export_roundtrips(tmp_path: Path) -> None:
    result = run_chunking(FIXTURE, _config(), tmp_path / "out")
    lines = (result.output_dir / "chunks.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == len(result.chunks)
    for line in lines:
        CorpusChunk.model_validate_json(line)  # each line is a valid chunk
