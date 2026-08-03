"""Versioned prompt family with content hashes.

Prompts live on disk (``prompts/direct/*.md``), not in source, and each carries a SHA-256
content hash recorded in the run manifest and stamped onto every generated record's provenance
(DESIGN.md §12). Rendering replaces ``{{token}}`` placeholders so literal braces in examples
are safe.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from data2qa.ids import sha256_text

DEFAULT_PROMPT_BASE = "prompts/direct"


@dataclass(frozen=True)
class Prompt:
    id: str
    text: str
    content_hash: str


@dataclass(frozen=True)
class PromptFamily:
    version: str
    system: Prompt
    stage1: Prompt
    stage2: Prompt

    def hashes(self) -> dict[str, str]:
        return {
            "system": self.system.content_hash,
            "stage1_candidates": self.stage1.content_hash,
            "stage2_qa": self.stage2.content_hash,
        }


def load_prompt(path: str | Path) -> Prompt:
    text = Path(path).read_text(encoding="utf-8")
    return Prompt(id=Path(path).stem, text=text, content_hash=sha256_text(text))


def load_prompt_family(version: str, base: str | Path = DEFAULT_PROMPT_BASE) -> PromptFamily:
    root = Path(base)
    return PromptFamily(
        version=version,
        system=load_prompt(root / "system.md"),
        stage1=load_prompt(root / "stage1_candidates.md"),
        stage2=load_prompt(root / "stage2_qa.md"),
    )


def render(template: str, **values: object) -> str:
    """Replace ``{{key}}`` tokens in a prompt template with the given values."""
    out = template
    for key, value in values.items():
        out = out.replace("{{" + key + "}}", str(value))
    return out
