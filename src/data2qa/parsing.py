"""PDF -> per-page text, with page provenanc preserved.

A `PageText` carries a 1-indexed page number matching the benchmark's '<doc>_page_NNNN.png' convention (PyMuPDF page 0 -> page 1). The parser is an interface; the PyMuPDF implementation is the Phase-1 default. To match the paper exactly, add an `UnstructuredParser` later without changing callers."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

_log = logging.getLogger(__name__)


class PDFParser(Protocol):
    def parse(self, pdf_path: Path) -> list[PageText]: ...


class PyMuPDFParser:
    """Per-page text extraction via PyMuPDF (fitz). Local, no external service."""

    def parse(self, pdf_path: Path) -> list[PageText]:
        import fitz  # PyMuPDF, lazy import

        doc_id = pdf_path.stem
        out: list[PageText] = []
        with fitz.open(pdf_path) as doc:
            for i, page in enumerate(doc):
                out.append(PageText(doc_id=doc_id, page=i + 1, text=page.get_text("text")))
        return out


@dataclass
class PageText:
    doc_id: str
    page: int  # 1-indexed, matching the benchmark's '<doc>_page_NNNN.png' convention
    text: str


def iter_pdf_paths(pdf_dir: str | Path, doc_ids: set[str] | None = None) -> Iterator[Path]:
    """Yield PDF paths under pdf_dir, optionally restricted to a doc_id set."""
    root = Path(pdf_dir)
    if not root.exists():
        raise FileNotFoundError(f"PDF directory does not exist: {root}")
    for p in sorted(root.glob("**/*.pdf")):
        if doc_ids is None or p.stem in doc_ids:
            yield p


def parse_chunks(
    pdf_dir: str | Path, doc_ids: set[str] | None = None, parser: PDFParser | None = None
) -> Iterator[PageText]:
    """Parse every selected PDF, yielding PageText objects lazily."""
    parser = parser or PyMuPDFParser()
    n_docs = 0
    for pdf_path in iter_pdf_paths(pdf_dir, doc_ids):
        try:
            pages = parser.parse(pdf_path)
        except Exception as e:  # corrupt PDF should not abort the whole build
            _log.warning("Failed to parse %s: %s", pdf_path, e)
            continue
        n_docs += 1
        yield from pages
    _log.info("Parsed %d documents from %s", n_docs, pdf_dir)
