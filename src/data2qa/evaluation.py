"""End-to-end orchestration: build index, run predictions, evaluate.

Kept as three stages so generation and judging can be re-run independently:
  build_index  : parse PDFs -> chunk -> embed -> persist
  run_predictions : retrieve + generate over the QA set -> predictions.jsonl
  evaluate     : retrieval metrics (from predictions) + LLM judges -> metrics.json
"""

from __future__ import annotations

import logging
from data2qa.utils import setup_logging
from .config import ExperimentConfig
from .data import load_qa, QAItem
from .parsing import PageText, parse_chunks
from .chunking import make_chunker, Chunk

setup_logging()
_log = logging.getLogger(__name__)


def _scope_doc_ids(cfg: ExperimentConfig, qa: list[QAItem]) -> set[str] | None:
    if cfg.retrieval.corpus_scope == "full":
        return None  # all PDFs in pdf_dir
    if cfg.retrieval.corpus_scope == "referenced":
        ids: set[str] = set()
        for item in qa:
            ids |= item.gt_doc_ids
        _log.warning(
            "corpus_scope='referenced': indexing only %d referenced docs. "
            "Retrieval scores are inflated; use 'full' for paper-comparable numbers.",
            len(ids),
        )
        return ids
    raise ValueError(f"Unknown corpus_scope: {cfg.retrieval.corpus_scope!r}")


def build_index(cfg: ExperimentConfig) -> None:
    qa = load_qa(
        cfg.domain,
        cfg.paths.qa_path or None,
    )
    doc_ids = _scope_doc_ids(cfg, qa)

    page_texts: list[PageText] = list(parse_chunks(cfg.paths.pdf_dir, doc_ids))
    by_doc: dict[str, list[PageText]] = {}
    for pt in page_texts:
        by_doc.setdefault(pt.doc_id, []).append(pt)

    chunker = make_chunker(
        cfg.chunking.strategy,
        cfg.chunking.chunk_size,
        cfg.chunking.chunk_overlap,
        cfg.chunking.min_chunk_chars,
    )
    chunks: list[Chunk] = []

    for doc_id, pages in by_doc.items():
        pages.sort(key=lambda p: p.page)
        chunks.extend(chunker.chunk_document(pages))
    _log.info("Built %d chunks from %d documents", len(chunks), len(by_doc))

    embedder = make_embedding_backend(
        cfg.embedding.backend, cfg.embedding.model, cfg.embedding.query_instruction
    )
    index = VectorIndex.build(chunks, embedder, batch_size=cfg.embedding.batch_size)
    index.save(
        cfg.paths.index_dir,
        page_texts=page_texts,
        manifest_extra={
            "domain": cfg.domain,
            "embedding_backend": cfg.embedding.backend,
            "embedding_model": cfg.embedding.model,
            "chunking": cfg.chunking.strategy,
            "corpus_scope": cfg.retrieval.corpus_scope,
        },
    )
