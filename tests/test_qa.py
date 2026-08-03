"""Common QA contract tests: reference validation, determinism, schema, and exit-gate round-trip."""

from __future__ import annotations

import json
from pathlib import Path

from data2qa.canonical import load_canonical_document
from data2qa.chunking.chunker import chunk_document
from data2qa.chunking.config import ChunkConfig
from data2qa.qa.config import QAConfig
from data2qa.qa.corpus import Corpus, load_corpus
from data2qa.qa.export import load_qa_jsonl, load_qa_records
from data2qa.qa.models import (
    EvidenceRef,
    QAProvenance,
    QARecord,
    compute_qa_id,
    qa_record_json_schema,
)
from data2qa.qa.pipeline import run_qa_validation
from data2qa.qa.validation import validate_qa

CANONICAL = Path("tests/fixtures/chunking/canonical_document.json")
QA_FIXTURES = Path("tests/fixtures/qa")
SCHEMA_FILE = Path("schemas/qa_record.schema.json")
DOC = "doc_chunkgolden01"


def _ev(chunk: str, element_ids: list[str], pages: list[int]) -> EvidenceRef:
    return EvidenceRef(
        document_id=DOC, chunk_id=f"{DOC}::{chunk}", element_ids=element_ids, pages=pages
    )


def _corpus() -> Corpus:
    document = load_canonical_document(CANONICAL)
    chunks = chunk_document(document, ChunkConfig())
    return Corpus.from_document_and_chunks(document, chunks)


def _write_chunks(tmp_path: Path) -> Path:
    document = load_canonical_document(CANONICAL)
    chunks = chunk_document(document, ChunkConfig())
    path = tmp_path / "chunks.jsonl"
    with path.open("w", encoding="utf-8") as handle:
        for chunk in chunks:
            handle.write(json.dumps(chunk.model_dump(mode="json"), sort_keys=True) + "\n")
    return path


def _record(**overrides) -> QARecord:
    """A valid QA record over the golden corpus; overrides tweak it. qa_id is recomputed
    from the final question/answer/evidence unless explicitly overridden."""
    fields = dict(
        qa_type="information_lookup",
        direction="forward",
        answer_format="short_text",
        hop_count=1,
        question="What symptom indicates the motor fault?",
        answer="The motor does not rotate when the start command is issued.",
        evidence=[_ev("c0000", ["el_symptom"], [1])],
        graph_path=None,
        provenance=QAProvenance(kind="human"),
        split="dev",
        group_id=DOC,
        qa_config_version="qa_v1",
        schema_version="1",
    )
    fields.update(overrides)
    explicit_id = fields.pop("qa_id", None)
    qa_id = explicit_id or compute_qa_id(fields["question"], fields["answer"], fields["evidence"])
    return QARecord(qa_id=qa_id, **fields)


# --------------------------------------------------------------------------------------
# The hand-authored fixtures validate clean against the golden corpus.
# --------------------------------------------------------------------------------------
def test_authored_fixtures_are_valid() -> None:
    corpus = _corpus()
    records = load_qa_records(QA_FIXTURES)
    assert {r.qa_type.value for r in records} == {
        "information_lookup",
        "procedure_retrieval",
        "troubleshooting",
        "reverse_direction_reasoning",
    }
    for record in records:
        assert validate_qa(record, corpus) == []


# --------------------------------------------------------------------------------------
# Targeted invalid cases each surface exactly the expected failure.
# --------------------------------------------------------------------------------------
def test_empty_evidence_fails() -> None:
    failures = validate_qa(_record(evidence=[]), _corpus())
    assert any("evidence is empty" in f for f in failures)


def test_dangling_element_ref_fails() -> None:
    record = _record(evidence=[_ev("c0000", ["el_nope"], [1])])
    failures = validate_qa(record, _corpus())
    assert any("unknown element_id 'el_nope'" in f for f in failures)


def test_element_not_member_of_chunk_fails() -> None:
    # el_step_1 exists but lives in c0002, not c0000.
    record = _record(evidence=[_ev("c0000", ["el_step_1"], [2])])
    failures = validate_qa(record, _corpus())
    assert any("not a member of chunk" in f for f in failures)


def test_page_mismatch_fails() -> None:
    record = _record(evidence=[_ev("c0000", ["el_symptom"], [2])])
    failures = validate_qa(record, _corpus())
    assert any("do not match evidence element pages" in f for f in failures)


def test_unknown_chunk_fails() -> None:
    record = _record(evidence=[_ev("c9999", ["el_symptom"], [1])])
    failures = validate_qa(record, _corpus())
    assert any("unknown chunk_id" in f for f in failures)


def test_model_provenance_requires_prompt_id() -> None:
    record = _record(provenance=QAProvenance(kind="model", model_id="claude-opus-4-8"))
    failures = validate_qa(record, _corpus())
    assert any("missing prompt_id" in f for f in failures)


def test_missing_split_fails() -> None:
    failures = validate_qa(_record(split="  "), _corpus())
    assert any("split is empty" in f for f in failures)


def test_missing_group_id_fails() -> None:
    failures = validate_qa(_record(group_id=""), _corpus())
    assert any("group_id is empty" in f for f in failures)


def test_tampered_qa_id_fails() -> None:
    failures = validate_qa(_record(qa_id="qa_deadbeefdeadbeef"), _corpus())
    assert any("does not match derived id" in f for f in failures)


def test_graph_path_inconsistent_with_hop_count_fails() -> None:
    record = _record(hop_count=1, graph_path=["Fault", "Cause", "Action"])
    failures = validate_qa(record, _corpus())
    assert any("inconsistent with graph_path" in f for f in failures)


def test_consistent_graph_path_passes() -> None:
    record = _record(hop_count=2, graph_path=["Fault", "Cause", "Action"])
    assert validate_qa(record, _corpus()) == []


# --------------------------------------------------------------------------------------
# Schema currency and the exit-gate round-trip.
# --------------------------------------------------------------------------------------
def test_committed_schema_is_current() -> None:
    committed = json.loads(SCHEMA_FILE.read_text(encoding="utf-8"))
    assert committed == qa_record_json_schema()


def test_exit_gate_corpus_validate_export_reload(tmp_path: Path) -> None:
    chunks_path = _write_chunks(tmp_path)
    result = run_qa_validation(CANONICAL, chunks_path, QA_FIXTURES, QAConfig(), tmp_path / "out")

    assert result.ok
    assert result.report == {}
    assert result.run_manifest["qa_count"] == 4

    reloaded = load_qa_jsonl(result.output_dir / "qa.jsonl")
    originals = load_qa_records(QA_FIXTURES)
    by_id = {r.qa_id: r.model_dump(mode="json") for r in reloaded}
    assert by_id == {r.qa_id: r.model_dump(mode="json") for r in originals}


def test_load_corpus_from_disk(tmp_path: Path) -> None:
    chunks_path = _write_chunks(tmp_path)
    corpus = load_corpus(CANONICAL, chunks_path)
    assert DOC in corpus.document_ids
    assert "el_symptom" in corpus.chunk_elements[f"{DOC}::c0000"]
