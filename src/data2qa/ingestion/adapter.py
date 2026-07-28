"""Docling adapter: the only place Docling is imported.

Everything outside this module works with the plain ``ExtractionResult`` /
``ExtractedElement`` data types and the ``SourceConverter`` protocol, so the pipeline
can be driven by a fake converter in tests and Docling stays behind an adapter boundary
(DESIGN.md: "keep method-specific libraries behind adapters"). The real Docling import is
deferred to ``DoclingConverter.convert`` so importing this module never requires Docling.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol, runtime_checkable

from data2qa.ingestion.config import PipelineCfg

# A page-space rectangle as (x0, y0, x1, y1); normalisation is deferred (open question).
BBox = tuple[float, float, float, float]


@dataclass
class ExtractedElement:
    """One extracted element, normalised away from any Docling-specific types."""

    page_number: int
    element_type: str
    text: str
    heading_path: list[str] = field(default_factory=list)
    bounding_box: BBox | None = None
    confidence: float = 1.0


@dataclass
class ExtractionResult:
    """The normalised output of converting a single source document."""

    extractor_name: str
    extractor_version: str
    page_count: int
    elements: list[ExtractedElement]
    markdown: str


@runtime_checkable
class SourceConverter(Protocol):
    """A converter turns a source file into a normalised ``ExtractionResult``."""

    def convert(self, pdf_path: Path, pipeline: PipelineCfg) -> ExtractionResult: ...


# Docling item labels that carry heading context, with the depth they occupy.
_HEADING_LABELS = {"title": 0, "section_header": 1}


class DoclingConverter:
    """Concrete :class:`SourceConverter` backed by Docling."""

    def convert(self, pdf_path: Path, pipeline: PipelineCfg) -> ExtractionResult:
        # Imported lazily so the adapter boundary holds and the dependency is only
        # required when a real conversion actually runs.
        from importlib.metadata import version

        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.pipeline_options import PdfPipelineOptions
        from docling.document_converter import DocumentConverter, PdfFormatOption

        options = PdfPipelineOptions()
        options.do_ocr = pipeline.do_ocr
        options.do_table_structure = pipeline.do_table_structure

        converter = DocumentConverter(
            format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)}
        )
        doc = converter.convert(str(pdf_path)).document

        elements = self._to_elements(doc)
        page_count = len(getattr(doc, "pages", {})) or (
            max((e.page_number for e in elements), default=1)
        )
        return ExtractionResult(
            extractor_name="docling",
            extractor_version=version("docling"),
            page_count=page_count,
            elements=elements,
            markdown=doc.export_to_markdown(),
        )

    @staticmethod
    def _to_elements(doc) -> list[ExtractedElement]:
        elements: list[ExtractedElement] = []
        headings: dict[int, str] = {}

        for item, _level in doc.iterate_items():
            label = str(getattr(item, "label", "") or "")
            if not label:
                continue

            text = (getattr(item, "text", "") or "").strip()
            if not text and hasattr(item, "export_to_markdown"):
                # Tables have no `.text`; render their structure to Markdown instead.
                try:
                    text = (item.export_to_markdown(doc) or "").strip()
                except TypeError:
                    text = (item.export_to_markdown() or "").strip()
            if not text:
                # Skip items with no textual content (e.g. bare pictures) in this slice.
                continue

            prov = getattr(item, "prov", None) or []
            if not prov:
                continue
            page_number = int(prov[0].page_no)
            bbox = _bbox_of(prov[0])

            if label in _HEADING_LABELS:
                depth = _HEADING_LABELS[label]
                headings = {d: h for d, h in headings.items() if d < depth}
                headings[depth] = text

            elements.append(
                ExtractedElement(
                    page_number=page_number,
                    element_type=label,
                    text=text,
                    heading_path=[headings[d] for d in sorted(headings)],
                    bounding_box=bbox,
                )
            )
        return elements


def _bbox_of(prov) -> BBox | None:
    bbox = getattr(prov, "bbox", None)
    if bbox is None:
        return None
    try:
        return (float(bbox.l), float(bbox.t), float(bbox.r), float(bbox.b))
    except AttributeError:
        return None
