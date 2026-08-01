"""Typed chunk configuration and its deterministic hash.

Chunking parameters are versioned (`version`) and their resolved hash is recorded in the
run manifest, so a corpus is reproducible from committed inputs. Parameters live here, not
in source.
"""

from __future__ import annotations

import json
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict

from data2qa.ids import sha256_text


class ChunkConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: str = "chunk_v1"
    schema_version: str = "1"
    target_tokens: int = 220  # whitespace-word soft target for narrative chunks
    min_chunk_tokens: int = 5  # drop trivially small narrative chunks

    def resolved(self) -> dict:
        return self.model_dump(mode="json")

    def config_hash(self) -> str:
        blob = json.dumps(
            self.resolved(), sort_keys=True, ensure_ascii=False, separators=(",", ":")
        )
        return sha256_text(blob)


def load_chunk_config(path: str | Path) -> ChunkConfig:
    """Load and validate a chunk configuration from YAML."""
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    return ChunkConfig.model_validate(data)
