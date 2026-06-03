"""Stage 1 — Extract text from PDFs.

Primary path: PyMuPDF (`pymupdf`/`fitz`) — fast, robust, preserves page/structure
and needs no system services. For born-digital PDFs this is all you need.

OCR fallback: some domain documents are scanned images. When a page yields too
little text, we render it to an image (still via PyMuPDF — no Poppler needed)
and OCR it with pytesseract. This keeps the dependency footprint small:
just `pymupdf` + `pytesseract` (+ the system `tesseract-ocr` binary).

Output: data/interim/extracted.jsonl — one record per (doc, page).
"""

from __future__ import annotations

import logging
from pathlib import Path

import fitz  # PyMuPDF

from .config import Config, load_config
from .io_utils import doc_id_for, write_jsonl
from .logging_setup import setup_logging

log = logging.getLogger("agentic_bench.extract")


def _ocr_page(page: fitz.Page, dpi: int, lang: str) -> str:
    """Render a page to an image and OCR it. Imported lazily so the dep is
    only required when OCR actually runs."""
    import io

    import pytesseract
    from PIL import Image

    pix = page.get_pixmap(dpi=dpi)
    img = Image.open(io.BytesIO(pix.tobytes("png")))
    return pytesseract.image_to_string(img, lang=lang)


def extract_pdf(pdf_path: Path, cfg: Config) -> list[dict]:
    file_bytes = pdf_path.read_bytes()
    doc_id = doc_id_for(file_bytes)
    records: list[dict] = []

    with fitz.open(stream=file_bytes, filetype="pdf") as doc:
        for page_no, page in enumerate(doc):
            text = page.get_text("text").strip()
            ocr_used = False
            if cfg.extract.ocr_fallback and len(text) < cfg.extract.ocr_min_chars:
                log.info(
                    "OCR fallback: %s page %d (%d chars)",
                    pdf_path.name,
                    page_no,
                    len(text),
                )
                text = _ocr_page(
                    page, cfg.extract.ocr_dpi, cfg.extract.ocr_lang
                ).strip()
                ocr_used = True
            records.append(
                {
                    "doc_id": doc_id,
                    "source_filename": pdf_path.name,
                    "page": page_no,
                    "text": text,
                    "ocr_used": ocr_used,
                    "n_chars": len(text),
                }
            )
    log.info(
        "Extracted %d pages from %s (doc_id=%s)", len(records), pdf_path.name, doc_id
    )
    return records


def main() -> None:
    cfg = load_config()
    setup_logging(cfg.log_level)
    raw_dir = cfg.paths.raw
    pdfs = sorted(raw_dir.glob("*.pdf"))
    if not pdfs:
        raise SystemExit(f"No PDFs found in {raw_dir}/")

    all_records: list[dict] = []
    for pdf in pdfs:
        all_records.extend(extract_pdf(pdf, cfg))

    out = cfg.paths.interim / "extracted.jsonl"
    n = write_jsonl(out, all_records)
    log.info("Wrote %d page records -> %s", n, out)


if __name__ == "__main__":
    main()
