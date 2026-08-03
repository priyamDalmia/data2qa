"""Deterministic, corpus-grounded validation of QA records.

One check per "Minimum validation" bullet in docs/TASK.md (M2-S1). Returns a list of
human-readable failure messages (empty means valid) rather than raising, so a run can report
every problem across a fixture set at once. No model call, no judgement — schema and reference
checks only (DESIGN.md §9 layer 1).
"""

from __future__ import annotations

from data2qa.qa.corpus import Corpus
from data2qa.qa.models import ProvenanceKind, QARecord, compute_qa_id


def validate_qa(record: QARecord, corpus: Corpus) -> list[str]:
    """Return a list of validation failures for one QA record (empty == valid)."""
    failures: list[str] = []

    # Identifier integrity: the id must be the content-addressed derivation.
    expected_id = compute_qa_id(record.question, record.answer, record.evidence)
    if record.qa_id != expected_id:
        failures.append(f"qa_id {record.qa_id!r} does not match derived id {expected_id!r}")

    # Split and grouping must be present (assignment logic is deferred to M2-S3).
    if not record.split.strip():
        failures.append("split is empty")
    if not record.group_id.strip():
        failures.append("group_id is empty")

    # Provenance completeness: human, or model with generator + prompt identifiers.
    if record.provenance.kind is ProvenanceKind.model:
        if not record.provenance.model_id:
            failures.append("model provenance is missing model_id")
        if not record.provenance.prompt_id:
            failures.append("model provenance is missing prompt_id")

    # Hop count and graph path agree when a path is present (edges == nodes - 1).
    if record.graph_path is not None:
        expected_hops = len(record.graph_path) - 1
        if record.hop_count != expected_hops:
            failures.append(
                f"hop_count {record.hop_count} inconsistent with graph_path of "
                f"{len(record.graph_path)} nodes (expected {expected_hops})"
            )

    # Evidence must be non-empty and every reference must resolve against the corpus.
    if not record.evidence:
        failures.append("evidence is empty")
    for i, ref in enumerate(record.evidence):
        failures.extend(f"evidence[{i}]: {msg}" for msg in _validate_evidence(ref, corpus))

    return failures


def _validate_evidence(ref, corpus: Corpus) -> list[str]:
    failures: list[str] = []

    if ref.document_id not in corpus.document_ids:
        failures.append(f"unknown document_id {ref.document_id!r}")
    if ref.chunk_id not in corpus.chunk_elements:
        failures.append(f"unknown chunk_id {ref.chunk_id!r}")
        return failures  # element/page checks need the chunk to exist
    if corpus.chunk_document[ref.chunk_id] != ref.document_id:
        failures.append(
            f"chunk {ref.chunk_id!r} belongs to document "
            f"{corpus.chunk_document[ref.chunk_id]!r}, not {ref.document_id!r}"
        )

    if not ref.element_ids:
        failures.append("element_ids is empty")

    members = corpus.chunk_elements[ref.chunk_id]
    element_pages: set[int] = set()
    for element_id in ref.element_ids:
        if element_id not in corpus.element_page:
            failures.append(f"unknown element_id {element_id!r}")
            continue
        if element_id not in members:
            failures.append(
                f"element {element_id!r} is not a member of chunk {ref.chunk_id!r}"
            )
        element_pages.add(corpus.element_page[element_id])

    # Pages must agree with the pages of the referenced elements.
    if element_pages and set(ref.pages) != element_pages:
        failures.append(
            f"pages {sorted(ref.pages)} do not match evidence element pages "
            f"{sorted(element_pages)}"
        )

    return failures


def validate_records(records: list[QARecord], corpus: Corpus) -> dict[str, list[str]]:
    """Validate many records; return {qa_id: failures} for records that have failures."""
    report: dict[str, list[str]] = {}
    for record in records:
        failures = validate_qa(record, corpus)
        if failures:
            report[record.qa_id] = failures
    return report
