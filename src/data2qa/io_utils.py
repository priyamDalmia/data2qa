"""Shared helpers: content-addressed IDs and JSONL I/O.

Lineage backbone: IDs are derived from content (SHA-256), so identical inputs
get identical IDs across machines and runs. A chunk_id embeds its doc_id, so
every record is self-describing about where it came from:

    doc_id   = doc_<sha8>
    chunk_id = <doc_id>::c<NNNN>
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def doc_id_for(file_bytes: bytes) -> str:
    """Content-addressed document id from the raw file bytes."""
    return f"doc_{sha256_bytes(file_bytes)[:8]}"


def chunk_id_for(doc_id: str, index: int) -> str:
    return f"{doc_id}::c{index:04d}"


def write_jsonl(path: str | Path, records: Iterable[dict[str, Any]]) -> int:
    """Write records as UTF-8 JSONL (one object per line). Returns count."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with path.open("w", encoding="utf-8") as f:
        for rec in records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            n += 1
    return n


def read_jsonl(path: str | Path) -> Iterator[dict[str, Any]]:
    """Stream records from a JSONL file."""
    with Path(path).open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                yield json.loads(line)
