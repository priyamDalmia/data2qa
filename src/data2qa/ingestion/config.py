"""Typed ingestion configuration and its deterministic hash.

The resolved configuration is written alongside every run and its hash is recorded in
both the canonical document (`extraction_config_hash`) and the run manifest, so a run is
reproducible from committed inputs. Experimental parameters live here, not in source.
"""

from __future__ import annotations

import json
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field

from data2qa.ids import sha256_text
from data2qa.ingestion.quality import QualityThresholds


class ExtractorCfg(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = "docling"


class PipelineCfg(BaseModel):
    model_config = ConfigDict(extra="forbid")

    do_ocr: bool = False
    do_table_structure: bool = True
    ocr_language: list[str] = Field(default_factory=lambda: ["en"])


class OutputCfg(BaseModel):
    model_config = ConfigDict(extra="forbid")

    root: str = "outputs/ingest"


class IngestionConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    seed: int = 0
    extractor: ExtractorCfg = Field(default_factory=ExtractorCfg)
    pipeline: PipelineCfg = Field(default_factory=PipelineCfg)
    output: OutputCfg = Field(default_factory=OutputCfg)
    quality: QualityThresholds = Field(default_factory=QualityThresholds)

    def resolved(self) -> dict:
        """The fully resolved configuration as a plain, JSON-serialisable dict."""
        return self.model_dump(mode="json")

    def config_hash(self) -> str:
        """Deterministic SHA-256 over the resolved configuration."""
        blob = json.dumps(
            self.resolved(), sort_keys=True, ensure_ascii=False, separators=(",", ":")
        )
        return sha256_text(blob)


def load_ingestion_config(path: str | Path) -> IngestionConfig:
    """Load and validate an ingestion configuration from YAML."""
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    return IngestionConfig.model_validate(data)
