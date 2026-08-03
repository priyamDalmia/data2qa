"""Typed direct-generation configuration and its deterministic hash.

Provider, model, and sampling parameters are versioned config, not source (DESIGN.md §12).
The default model per provider is the cheapest/fastest; override it in the YAML. `resolved()`
inlines the effective model so `config_hash()` captures exactly what a run used.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict

from data2qa.ids import sha256_text

Provider = Literal["anthropic", "openai"]

# Cheapest/fastest default per provider; a run may override `model` in the YAML.
DEFAULT_MODELS: dict[str, str] = {
    "anthropic": "claude-haiku-4-5",
    "openai": "gpt-4o-mini",
}


class GenerationConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: Provider = "anthropic"
    model: str | None = None  # None -> DEFAULT_MODELS[provider]
    temperature: float = 0.0
    max_tokens: int = 1024
    seed: int = 0
    prompt_family_version: str = "direct_v1"
    max_candidates: int = 30  # total QA candidates attempted per run
    max_candidates_per_chunk: int = 3
    max_retries: int = 2  # extra structured-output attempts on malformed/invalid payloads
    split: str = "dev"

    def resolved_model(self) -> str:
        return self.model or DEFAULT_MODELS[self.provider]

    def resolved(self) -> dict:
        data = self.model_dump(mode="json")
        data["model"] = self.resolved_model()
        return data

    def config_hash(self) -> str:
        blob = json.dumps(
            self.resolved(), sort_keys=True, ensure_ascii=False, separators=(",", ":")
        )
        return sha256_text(blob)


def load_generation_config(path: str | Path) -> GenerationConfig:
    """Load and validate a direct-generation configuration from YAML."""
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    return GenerationConfig.model_validate(data)
