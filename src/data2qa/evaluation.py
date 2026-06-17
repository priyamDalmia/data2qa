"""End-to-end orchestration: build index, run predictions, evaluate.

Kept as three stages so generation and judging can be re-run independently:
  build_index  : parse PDFs -> chunk -> embed -> persist
  run_predictions : retrieve + generate over the QA set -> predictions.jsonl
  evaluate     : retrieval metrics (from predictions) + LLM judges -> metrics.json
"""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path

from data2qa.utils import setup_logging

from .chunking import Chunk, make_chunker
from .config import ExperimentConfig
from .data import QAItem, load_qa
from .embedding import make_embedding_backend
from .parsing import PageText, parse_chunks
from .retrieval import VectorIndex

setup_logging()
_log = logging.getLogger(__name__)


# --------------------------------------------------------------------------- #
# Stage 1: build the index
# --------------------------------------------------------------------------- #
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


# --------------------------------------------------------------------------- #
# Stage 2: run predictions (retrieve + generate)
# --------------------------------------------------------------------------- #
def _run_dir(cfg: ExperimentConfig) -> Path:
    d = Path(cfg.paths.runs_dir) / cfg.name
    d.mkdir(parents=True, exist_ok=True)
    return d


def run_predictions(cfg: ExperimentConfig) -> None:
    qa = load_qa(
        cfg.domain,
        cfg.paths.qa_path or None,
        limit=cfg.limit,
    )
    index = VectorIndex.load(cfg.paths.index_dir)
    embedder = make_embedding_backend(
        cfg.embedding.backend, cfg.embedding.model, cfg.embedding.query_instruction
    )
    retriever = TextRetriever(index, embedder)
    llm = make_llm_backend(cfg.llm.backend, cfg.llm.model)
    pipe = TextRAGPipeline(
        retriever,
        llm,
        top_k=cfg.retrieval.top_k,
        temperature=cfg.llm.temperature,
        max_tokens=cfg.llm.max_tokens,
    )

    run_dir = _run_dir(cfg)
    cfg.save_yaml(run_dir / "config.yaml")
    pred_path = run_dir / "predictions.jsonl"

    t0 = time.time()
    cfg.save_time(run_dir / "config.yaml")
    pred_path = run_dir / "predictions.jsonl"

    t0 = time.time()

    with open(pred_path, "w") as f:
        for i, item in enumerate(qa, 1):
            res = pipe.run(item)
            rec = {
                "qid": item.qid,
                "question": item.question,
                "question_type": item.question_type,
                "answer_type": item.answer_type,
                "domain": item.domain,
                "gold": item.answer,
                "response": res.response,
                "gt_pages": [[r.doc_id, r.page] for r in item.gt_pages],
                "retrieved": [
                    {
                        "chunk_id": r.chunk_id,
                        "doc_id": r.doc_id,
                        "pages": list(r.pages),
                        "score": r.score,
                    }
                    for r in res.retrieved
                ],
                "usage": res.usage,
            }
            f.write(json.dumps(rec) + "\n")
            if i % 20 == 0:
                _log.info("Processed %d/%d QA items (%.1f%%)", i, len(qa), i / len(qa) * 100)
    _log.info("Finished predictions in %.1f minutes: %s", (time.time() - t0) / 60, pred_path)
    return pred_path
