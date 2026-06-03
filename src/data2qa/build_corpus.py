"""Stage 2 — Build the corpus.

Consolidates page-level extraction into one record per document, applies light
normalization, and emits a manifest. We keep page boundaries in `page_offsets`
so downstream chunks can still report which page a span came from.

Outputs:
  data/corpus/corpus.jsonl   — one record per document (normalized full text)
  data/corpus/manifest.jsonl — one row per document (provenance + stats)
"""

from __future__ import annotations

import logging
import re
from collections import defaultdict

from .config import load_config
from .io_utils import read_jsonl, write_jsonl
from .logging_setup import setup_logging

log = logging.getLogger("agentic_bench.corpus")


def normalize(text: str) -> str:
    """Conservative cleanup: fix hyphenated line breaks, collapse whitespace.
    Kept deliberately minimal — over-aggressive cleaning destroys evidence
    offsets and is hard to reproduce/justify in a paper."""
    text = re.sub(r"-\n(\w)", r"\1", text)  # de-hyphenate across line breaks
    text = re.sub(r"[ \t]+", " ", text)  # collapse runs of spaces/tabs
    text = re.sub(r"\n{3,}", "\n\n", text)  # cap blank lines
    return text.strip()


def main() -> None:
    cfg = load_config()
    setup_logging(cfg.log_level)

    pages_by_doc: dict[str, list[dict]] = defaultdict(list)
    for rec in read_jsonl(cfg.paths.interim / "extracted.jsonl"):
        pages_by_doc[rec["doc_id"]].append(rec)

    corpus, manifest = [], []
    for doc_id, pages in pages_by_doc.items():
        pages.sort(key=lambda r: r["page"])
        parts, offsets, cursor = [], [], 0
        for p in pages:
            norm = normalize(p["text"])
            offsets.append(
                {"page": p["page"], "start": cursor, "end": cursor + len(norm)}
            )
            parts.append(norm)
            cursor += len(norm) + 2  # account for the "\n\n" join
        full_text = "\n\n".join(parts)

        corpus.append(
            {
                "doc_id": doc_id,
                "source_filename": pages[0]["source_filename"],
                "domain": cfg.domain,
                "text": full_text,
                "page_offsets": offsets,
            }
        )
        manifest.append(
            {
                "doc_id": doc_id,
                "source_filename": pages[0]["source_filename"],
                "domain": cfg.domain,
                "n_pages": len(pages),
                "n_chars": len(full_text),
                "any_ocr": any(p["ocr_used"] for p in pages),
            }
        )

    n1 = write_jsonl(cfg.paths.corpus / "corpus.jsonl", corpus)
    n2 = write_jsonl(cfg.paths.corpus / "manifest.jsonl", manifest)
    log.info("Built corpus: %d documents -> corpus.jsonl, %d manifest rows", n1, n2)


if __name__ == "__main__":
    main()
