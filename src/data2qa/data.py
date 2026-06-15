"""Dataset loading and the page-level identity used for retrieval matching."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

_log = logging.getLogger(__name__)

# Matches "<doc_id>_page_<NNNN>.png" (doc_id may contain underscores/digits).
_PAGE_RE = re.compile(r"^(?P<doc>.+?)_page_(?P<page>\d+)\.(?:png|jpg|jpeg)$", re.IGNORECASE)


def page_ref_from_image_path(path: str) -> PageRef:
    """Parse 'images/energy/0355944/0355944_page_0004.png' -> PageRef('0355944', 4)."""
    name = Path(path).name
    m = _PAGE_RE.match(name)
    if not m:
        raise ValueError(f"Cannot parse page reference from image path: {path!r}")
    return PageRef(doc_id=m.group("doc"), page=int(m.group("page")))


def page_refs_from_image_paths(paths: Iterable[str]) -> set[PageRef]:
    refs: set[PageRef] = set()
    for p in paths:
        try:
            refs.add(page_ref_from_image_path(p))
        except ValueError:
            _log.warning("Skipping unparseable image path: %s", p)
    return refs


# def _record_to_qa(
#     record: dict,
#     index: int,
#     domain: str,
# ) -> QAItem:
#     gt =
#     longdoc =
#     return QAItem()


def _load_hf(repo_id: str, split: str) -> list[dict]:
    from datasets import load_dataset  # lazy; optional dependency

    try:
        ds = load_dataset(repo_id, split=split)
    except Exception:
        # Some revisions ship a single 'test' split with a 'domain' column.
        ds = load_dataset(repo_id, split="test").filter(lambda x: x.get("domain") == split)
    return [dict(r) for r in ds]


def _load_local(qa_path: str) -> list[dict]:
    p = Path(qa_path)
    if p.suffix == ".jsonl":
        return [json.loads(line) for line in p.read_text().splitlines() if line.strip()]
    if p.suffix == ".json":
        obj = json.loads(p.read_text())
        return obj if isinstance(obj, list) else obj.get("data", [])
    if p.suffix == ".parquet":
        import pandas as pd  # lazy

        return pd.read_parquet(p).to_dict(orient="records")
    raise ValueError(f"Unsupported QA file type: {p.suffix}")


@dataclass(frozen=True)
class PageRef:
    """A single (document, 1-indexed page) location. Hashable for set ops."""

    doc_id: str
    page: int

    def __str__(self) -> str:
        return f"{self.doc_id}:{self.page}"


@dataclass
class QAItem:
    qid: str
    question: str
    answer: str
    question_type: str  # ground-truth complete answer
    answer_type: str  # ground-truth complete answer
    domain: str
    gt_pages: set[PageRef] = field(default_factory=set)  # page refs that
    longdoc_pages: set[PageRef] = field(default_factory=set)  # page refs that

    @property
    def gt_doc_ids(self) -> set[str]:
        return {r.doc_id for r in self.gt_pages | self.longdoc_pages}


def _record_to_qa(rec: dict, idx: int, domain: str) -> QAItem:
    gt = page_refs_from_image_paths(rec.get("gt_image_paths") or [])
    longdoc = page_refs_from_image_paths(rec.get("longdoc_image_paths") or [])
    return QAItem(
        qid=rec.get("qid") or rec.get("id") or f"{domain}-{idx:04d}",
        question=rec["question"],
        answer=rec["answer"],
        question_type=rec.get("question_type", "unknown"),
        answer_type=rec.get("answer_type", "unknown"),
        domain=rec.get("domain", domain),
        gt_pages=gt,
        longdoc_pages=longdoc,
    )


def load_qa(
    domain: str,
    qa_path: str | None = None,
    hf_repo_id: str = "Salesforce/UniDoc-Bench",
    hf_split: str | None = None,
    limit: int | None = None,
) -> list[QAItem]:
    """Load QA items for a domain."""
    records: list[dict]
    if qa_path:
        records = _load_local(qa_path)
        _log.info("Loaded %d QA records from %s", len(records), qa_path)
    else:
        records = _load_hf(hf_repo_id, hf_split or domain)
        _log.info(
            "Loaded %d QA records from HF repo %s split %s",
            len(records),
            hf_repo_id,
            hf_split or domain,
        )

    original_count = len(records)
    records = [r for r in records if r.get("domain", domain) == domain]
    _log.info(
        "Filtered to %d records for domain %s (from %d)", len(records), domain, original_count
    )
    items = [_record_to_qa(r, i, domain) for i, r in enumerate(records)]

    if limit is not None:
        items = items[:limit]
    return items
