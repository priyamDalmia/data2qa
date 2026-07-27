"""Deterministic, content-addressed identifiers.

Lineage backbone: IDs are derived from content (SHA-256), so identical inputs get
identical IDs across machines and runs, and every derived record is self-describing
about where it came from:

    document_id = doc_<sha12 of source hash>
    element_id  = <document_id>::e<NNNN>_<sha8 of text>
    chunk_id    = <document_id>::c<NNNN>

These are pure helpers. The golden fixture keeps its hand-authored IDs; this module
provides the derivation capability for real ingestion in later milestones.
"""

from __future__ import annotations

import hashlib


def sha256_text(text: str) -> str:
    """Hex SHA-256 of a UTF-8 string."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def document_id(source_hash: str) -> str:
    """Derive a stable document id from the source SHA-256 hash."""
    return f"doc_{source_hash[:12]}"


def element_id(document_id: str, reading_order: int, text: str) -> str:
    """Derive a stable element id from its document, reading order, and text."""
    return f"{document_id}::e{reading_order:04d}_{sha256_text(text)[:8]}"


def chunk_id(document_id: str, index: int) -> str:
    """Derive a stable chunk id from its document and positional index."""
    return f"{document_id}::c{index:04d}"
