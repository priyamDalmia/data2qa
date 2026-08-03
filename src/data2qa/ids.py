"""Deterministic, content-addressed identifiers.

Lineage backbone: IDs are derived from content (SHA-256), so identical inputs get
identical IDs across machines and runs, and every derived record is self-describing
about where it came from:

    document_id = doc_<first 16 hex of source SHA-256>
    element_id  = <document_id>::e<NNNN>_<sha8 of text>
    chunk_id    = <document_id>::c<NNNN>
    qa_id       = qa_<first 16 hex of SHA-256 over question+answer+evidence>

These are pure helpers. The golden fixture keeps its hand-authored IDs; this module
provides the derivation capability for real ingestion and source registration.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

# Number of source-hash hex characters embedded in a document id. Registry and
# canonical documents share this so a registered source and its canonical form
# derive the same id from the same bytes.
_DOCUMENT_ID_HEX_LEN = 16

# Number of SHA-256 hex characters embedded in a QA id.
_QA_ID_HEX_LEN = 16


def sha256_text(text: str) -> str:
    """Hex SHA-256 of a UTF-8 string."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: str | Path, chunk_bytes: int = 1 << 20) -> str:
    """Hex SHA-256 of a file, read in blocks so large files are never fully buffered."""
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(chunk_bytes), b""):
            digest.update(block)
    return digest.hexdigest()


def document_id(source_hash: str) -> str:
    """Derive a stable document id from the source SHA-256 hash."""
    return f"doc_{source_hash[:_DOCUMENT_ID_HEX_LEN]}"


def element_id(document_id: str, reading_order: int, text: str) -> str:
    """Derive a stable element id from its document, reading order, and text."""
    return f"{document_id}::e{reading_order:04d}_{sha256_text(text)[:8]}"


def chunk_id(document_id: str, index: int) -> str:
    """Derive a stable chunk id from its document and positional index."""
    return f"{document_id}::c{index:04d}"


def qa_id(question: str, answer: str, evidence: list[dict]) -> str:
    """Derive a stable QA id from its question, answer, and evidence references.

    `evidence` is a list of plain dicts (each an ``EvidenceRef`` dump). Element-id and page
    order within each reference is preserved (only dict keys are sorted), so identical QA
    content yields the same id across machines and runs.
    """
    blob = json.dumps(
        {"question": question, "answer": answer, "evidence": evidence},
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return f"qa_{sha256_text(blob)[:_QA_ID_HEX_LEN]}"
