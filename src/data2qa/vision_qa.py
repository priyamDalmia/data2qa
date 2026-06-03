"""Figure/table image -> structured data -> reasoning QA.

DESIGN PRINCIPLE (why this is shaped the way it is):
    The naive approach is "VLM writes a prose description -> LLM writes questions from the prose".

    That compounds errors: a misread chart yields a wrong description, and the LLM then emits confident questions with WRONG gold answers, silently poisoning the benchmark. The literature (DePlot; PlotQA; ChartQA) instead decomposes the task into (1) convert the image to a STRUCTURED table, then (2) reason over the table. We follow that:

      image --VLM--> FigureData (structured) --program--> (question, GOLD, evidence)

"""

from __future__ import annotations

import json
import logging
import os
import random
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from .config import Config, load_config
from .io_utils import read_jsonl, sha256_text, write_jsonl
from .logging_setup import setup_logging


# --------------------------------------------------------------------------- #
# Structured representation — charts AND tables linearize to this (DePlot idea)
# --------------------------------------------------------------------------- #
class FigureData(BaseModel):
    kind: Literal["table", "bar", "line", "scatter", "pie", "other"] = "table"
    title: str | None = None
    col_headers: list[str]  # e.g. ["2021", "2022", "2023"]
    row_labels: list[str]  # e.g. ["Region A", "Region B"]
    values: list[list[float | None]]  # values[r][c]; None = missing/non-numeric
    units: str | None = None

    def cell(self, r: int, c: int) -> float | None:
        return self.values[r][c]

    def numeric_column(self, c: int) -> list[tuple[int, float]]:
        """(row_index, value) for numeric cells in column c."""
        return [
            (r, self.values[r][c])
            for r in range(len(self.row_labels))
            if self.values[r][c] is not None
        ]


class FigureQAItem(BaseModel):
    item_id: str
    image_id: str
    domain: str
    question: str
    gold_answer: str
    answer_type: Literal["numeric", "categorical", "boolean"]
    reasoning_type: Literal[
        "lookup", "comparison", "aggregation", "difference", "extremum", "trend"
    ]
    difficulty: Literal["easy", "medium", "hard"]
    # supporting evidence = the exact cells used, by label (verifiable, human-readable)
    evidence_cells: list[dict]
    answer_computed_by: Literal["program"] = "program"  # NOT model-guessed
    # provenance / lineage
    source_doc_id: str | None = None
    page: int | None = None
    figure_kind: str = "table"
    description: str | None = None  # VLM prose — retrieval CONTEXT only
    generated_by: str = "vqa_v1"
    validation_status: Literal["draft", "auto_validated", "approved"] = "auto_validated"


# --------------------------------------------------------------------------- #
# 1. VLM extraction (the only networked part — isolated for testability)
# --------------------------------------------------------------------------- #
_EXTRACT_PROMPT = (
    "You are reading a chart or table. Return ONLY a JSON object with keys: "
    "kind (one of table,bar,line,scatter,pie,other), title, col_headers (list "
    "of strings), row_labels (list of strings), values (2D list, values[r][c] "
    "aligned to row_labels x col_headers; use null for any cell you cannot read "
    "with confidence), units, and description (one factual sentence). Do not "
    "guess numbers — use null when unsure. No prose outside the JSON."
)


def extract_structured_figure(image_path: str, cfg: Config) -> tuple[FigureData, str]:
    """Use the configured vision provider to convert the image into structured
    FigureData + a 1-line description. Returns (FigureData, description)."""
    import base64

    from .llm import chat

    raw = Path(image_path).read_bytes()
    media = "image/png" if image_path.lower().endswith("png") else "image/jpeg"
    text = chat(
        cfg,
        model=cfg.vision.model,
        prompt=_EXTRACT_PROMPT,
        image=(media, base64.b64encode(raw).decode()),
        max_tokens=cfg.vision.max_tokens,
        temperature=cfg.vision.temperature,
        force_json=True,
    )
    payload = json.loads(text[text.index("{") : text.rindex("}") + 1])
    description = payload.pop("description", None) or ""
    return FigureData(**payload), description


# --------------------------------------------------------------------------- #
# Orchestration
# --------------------------------------------------------------------------- #
def main() -> None:
    cfg = load_config()
    setup_logging(cfg.log_level)

    manifest = Path("data/figures/manifest.jsonl")
    if not manifest.exists():
        raise SystemExit(f"Missing {manifest} (image_path + optional ground truth).")

    all_items: list[dict] = []
    for rec in read_jsonl(manifest):
        image_path = rec["image_path"]
        image_id = "img_" + sha256_text(image_path)[:8]
        fig, description = extract_structured_figure(image_path, cfg)

        logging.info(f"Extracted data from {image_path}: {description}")


if __name__ == "__main__":
    main()
