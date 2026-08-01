"""Chunking run: canonical document JSON -> deterministic corpus chunks + run artifacts.

Writes:
    chunks.jsonl              -- one CorpusChunk per line
    corpus_chunk.schema.json  -- the chunk JSON Schema for this run
    run_manifest.json         -- reproducibility record (commit, config hash+version, counts)
"""

from __future__ import annotations

import json
import logging
import subprocess
from dataclasses import dataclass
from pathlib import Path

from data2qa.canonical import load_canonical_document
from data2qa.chunking.chunker import chunk_document
from data2qa.chunking.config import ChunkConfig
from data2qa.chunking.models import CorpusChunk, corpus_chunk_json_schema

log = logging.getLogger(__name__)


@dataclass
class ChunkingResult:
    chunks: list[CorpusChunk]
    output_dir: Path
    run_manifest: dict


def run_chunking(
    canonical_path: str | Path, config: ChunkConfig, output_dir: str | Path
) -> ChunkingResult:
    """Chunk one canonical document and write the corpus artifacts."""
    document = load_canonical_document(canonical_path)
    chunks = chunk_document(document, config)

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    write_chunks_jsonl(out_dir / "chunks.jsonl", chunks)
    _write_json(out_dir / "corpus_chunk.schema.json", corpus_chunk_json_schema())

    run_manifest = {
        "document_id": document.document_id,
        "code_commit": _git_commit(),
        "chunk_config_version": config.version,
        "chunk_schema_version": config.schema_version,
        "config_hash": config.config_hash(),
        "source_hash": document.source_hash,
        "canonical_path": str(canonical_path),
        "chunk_count": len(chunks),
        "seed": 0,
        "output_location": str(out_dir),
    }
    _write_json(out_dir / "run_manifest.json", run_manifest)

    log.info("wrote %d chunks to %s", len(chunks), out_dir)
    return ChunkingResult(chunks, out_dir, run_manifest)


def write_chunks_jsonl(path: str | Path, chunks: list[CorpusChunk]) -> None:
    """Write chunks as UTF-8 JSONL, one deterministic object per line."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as handle:
        for chunk in chunks:
            handle.write(
                json.dumps(chunk.model_dump(mode="json"), ensure_ascii=False, sort_keys=True)
                + "\n"
            )


def _write_json(path: Path, payload: dict) -> None:
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _git_commit() -> str:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True
        )
        return result.stdout.strip()
    except (subprocess.CalledProcessError, OSError):
        return "unknown"
