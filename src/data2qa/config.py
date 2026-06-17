"""Typed configuration loaded from params.yaml.

Why pydantic: a single validated object means a typo in params.yaml fails fast
with a clear error instead of silently changing an experiment. params.yaml is
the ONE place every tunable knob lives, and DVC tracks it, so any change to a
parameter is visible in `git diff` and triggers the right stage to re-run.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field


@dataclass
class PathsConfig:
    # Directory containing the extracted domain PDFs (e.g. .../energy/*.pdf).
    pdf_dir: str = "data/raw/energy"
    # Local QA file (.jsonl/.json/.parquet). If empty, load from HuggingFace.
    qa_path: str = ""
    # Where the built index (vectors + chunk metadata + page text) is persisted.
    index_dir: str = "data/benchmarks/energy_text_index"
    # Where run artifacts (predictions, metrics) are written.
    runs_dir: str = "outputs/runs"


@dataclass
class HFConfig:
    repo_id: str = "Salesforce/UniDoc-Bench"
    # The split to load when qa_path is empty. Domain name == split name.
    split: str = "energy"


@dataclass
class ChunkingConfig:
    # "page" -> one chunk per PDF page; "window" -> word sliding window.
    strategy: str = "page"
    chunk_size: int = 220  # words per window (window strategy only)
    chunk_overlap: int = 40  # word overlap between windows
    min_chunk_chars: int = 40  # drop near-empty chunks


@dataclass
class EmbeddingConfig:
    backend: str = "local"  # "local" | "openai"
    model: str = "BAAI/bge-small-en-v1.5"
    batch_size: int = 64
    # Instruction prepended to queries only (BGE-style). Empty to disable.
    query_instruction: str = "Represent this sentence for searching relevant passages: "


@dataclass
class LLMConfig:
    backend: str = "openai"  # "openai" | ...
    # model: str = "gpt-4.1"
    # temperature: float = 0.0
    # max_tokens: int = 1024


@dataclass
class JudgeConfig:
    backend: str = "openai"
    # model: str = "gpt-4.1-mini"
    # temperature: float = 0.0
    # max_tokens: int = 2048
    # # Whether to run the faithfulness judge (needs GT page text from the index).
    # faithfulness: bool = True


@dataclass
class RetrievalConfig:
    top_k: int = 10
    # "full"       -> index every PDF in pdf_dir (matches the paper).
    # "referenced" -> index only PDFs referenced by the QA set (fast smoke test;
    # #                 inflates retrieval scores, do NOT use for final numbers).
    corpus_scope: str = "referenced"


@dataclass
class ExperimentConfig:
    name: str = "energy_text_baseline"
    domain: str = "energy"
    modality: str = "text"
    limit: int | None = None
    seed: int = 0
    paths: PathsConfig = field(default_factory=PathsConfig)
    hf: HFConfig = field(default_factory=HFConfig)
    embedding: EmbeddingConfig = field(default_factory=EmbeddingConfig)
    retrieval: RetrievalConfig = field(default_factory=RetrievalConfig)
    chunking: ChunkingConfig = field(default_factory=ChunkingConfig)

    # ---- (de)serialization -------------------------------------------------
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ExperimentConfig":
        nested = {
            "paths": PathsConfig,
            "hf": HFConfig,
            "chunking": ChunkingConfig,
            "embedding": EmbeddingConfig,
            "llm": LLMConfig,
            "judge": JudgeConfig,
            "retrieval": RetrievalConfig,
        }
        kwargs: dict[str, Any] = {}
        for k, v in data.items():
            if k in nested and isinstance(v, dict):
                kwargs[k] = nested[k](**v)
            else:
                kwargs[k] = v
        return cls(**kwargs)

    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)

    @classmethod
    def from_yaml(cls, path: str | Path) -> "ExperimentConfig":
        with open(path, "r") as f:
            data = yaml.safe_load(f) or {}
        return cls.from_dict(data)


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
