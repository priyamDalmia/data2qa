"""Typed configuration loaded from params.yaml.

Why pydantic: a single validated object means a typo in params.yaml fails fast
with a clear error instead of silently changing an experiment. params.yaml is
the ONE place every tunable knob lives, and DVC tracks it, so any change to a
parameter is visible in `git diff` and triggers the right stage to re-run.
"""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, Field


class ExtractConfig(BaseModel):
    ocr_fallback: bool = True
    # If a page's extracted text is shorter than this, treat it as scanned
    # and run OCR on the rendered page image instead.
    ocr_min_chars: int = 100
    ocr_dpi: int = 300
    ocr_lang: str = "eng"


class ChunkConfig(BaseModel):
    chunk_size: int = 512  # target tokens per chunk
    chunk_overlap: int = 64  # token overlap between consecutive chunks
    min_chunk_chars: int = 50  # drop trivially short chunks


class QAConfig(BaseModel):
    retriever: str = "bm25"  # "bm25" (light, deterministic) — extend later
    top_k: int = 5
    model: str = "claude-sonnet-4-6"  # QA is high-volume; default to a fast model
    max_tokens: int = 1024
    temperature: float = 0.0  # 0.0 for reproducible answers
    prompt_version: str = "qa_v1"


class Paths(BaseModel):
    raw: Path = Path("data/raw")
    interim: Path = Path("data/interim")
    corpus: Path = Path("data/corpus")
    outputs: Path = Path("data/outputs")
    reports: Path = Path("reports")


class Config(BaseModel):
    seed: int = 42
    domain: str = "generic"
    log_level: str = "INFO"
    extract: ExtractConfig = Field(default_factory=ExtractConfig)
    chunk: ChunkConfig = Field(default_factory=ChunkConfig)
    qa: QAConfig = Field(default_factory=QAConfig)
    paths: Paths = Field(default_factory=Paths)


def load_config(path: str | Path = "params.yaml") -> Config:
    """Load and validate params.yaml. Missing file -> all defaults."""
    p = Path(path)
    raw = yaml.safe_load(p.read_text()) if p.exists() else {}
    return Config(**(raw or {}))


class VisionConfig(BaseModel):
    """Figure/table -> structured data -> QA tool.

    `model` defaults to a STRONG VLM: extraction accuracy is paramount because a
    misread cell becomes a wrong gold answer that silently poisons the benchmark.
    This stage runs once per figure offline, so the cost is justified (contrast
    with the high-volume QA reader, which uses a fast model)."""

    model: str = "claude-opus-4-8"
    max_tokens: int = 2048
    temperature: float = 0.0
    max_questions_per_figure: int = 8
    # If a ground-truth label/caption/data is supplied, verify the VLM extraction
    # against it and refuse to emit items when they disagree.
    require_label_grounding: bool = True
    prompt_version: str = "vqa_v1"
