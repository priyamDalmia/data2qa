"""Typed QA-contract configuration and its deterministic hash.

Versioned (`qa_config_version`) so a validation run is reproducible from committed inputs;
the resolved hash is recorded in the run manifest. Parameters live here, not in source.
"""

from __future__ import annotations

import json
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict

from data2qa.ids import sha256_text


class QAConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    qa_config_version: str = "qa_v1"
    schema_version: str = "1"

    def resolved(self) -> dict:
        return self.model_dump(mode="json")

    def config_hash(self) -> str:
        blob = json.dumps(
            self.resolved(), sort_keys=True, ensure_ascii=False, separators=(",", ":")
        )
        return sha256_text(blob)


def load_qa_config(path: str | Path) -> QAConfig:
    """Load and validate a QA configuration from YAML."""
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    return QAConfig.model_validate(data)
