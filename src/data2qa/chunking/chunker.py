"""Deterministic, structure-aware chunking of a canonical document.

Section-first: a whole section stays in one chunk while it fits the word-count target, and
splits at element boundaries only on overflow. Procedures and tables are atomic (a complete
procedure may exceed the target). Headings lead their content, warnings/notes stay with the
procedure or section they qualify, and ordered element IDs + page ranges are preserved.
"""

from __future__ import annotations

from data2qa.canonical import CanonicalDocument, Element
from data2qa.chunking.config import ChunkConfig
from data2qa.chunking.models import ChunkKind, CorpusChunk
from data2qa.ids import chunk_id
from data2qa.ingestion.quality import is_note, is_procedure_step, is_warning

_HEADING_TYPES = {"title", "section_header", "heading"}


def _count_tokens(text: str) -> int:
    return len(text.split())


def is_heading(element: Element) -> bool:
    return element.element_type in _HEADING_TYPES


def _raw_blocks(elements: list[Element]) -> list[tuple[ChunkKind, list[Element]]]:
    """Segment elements into atomic procedure/table blocks and narrative blocks."""
    blocks: list[tuple[ChunkKind, list[Element]]] = []
    i = 0
    n = len(elements)
    while i < n:
        if is_procedure_step(elements[i]):
            j = i
            while j < n and is_procedure_step(elements[j]):
                j += 1
            blocks.append(("procedure", elements[i:j]))
            i = j
        elif elements[i].element_type == "table":
            blocks.append(("table", [elements[i]]))
            i += 1
        else:
            j = i
            while j < n and not is_procedure_step(elements[j]) and elements[j].element_type != "table":
                j += 1
            blocks.append(("narrative", elements[i:j]))
            i = j
    return blocks


def _attach_context(
    blocks: list[tuple[ChunkKind, list[Element]]],
) -> list[tuple[ChunkKind, list[Element]]]:
    """Move a trailing heading (always) and warning/note (before a procedure) into the block.

    Keeps a heading with the procedure/table it introduces and a warning with the procedure it
    qualifies.
    """
    result = [(kind, list(els)) for kind, els in blocks]
    for i in range(len(result) - 1):
        kind, els = result[i]
        next_kind, next_els = result[i + 1]
        if kind != "narrative" or next_kind not in ("procedure", "table"):
            continue
        cut = len(els)
        while cut > 0:
            el = els[cut - 1]
            qualifies = is_heading(el) or (
                next_kind == "procedure" and (is_warning(el.text) or is_note(el.text))
            )
            if not qualifies:
                break
            cut -= 1
        moved = els[cut:]
        if moved:
            result[i] = (kind, els[:cut])
            result[i + 1] = (next_kind, moved + next_els)
    return [(kind, els) for kind, els in result if els]


def _has_content(els: list[Element]) -> bool:
    return any(not is_heading(e) for e in els)


def _split_narrative(els: list[Element], config: ChunkConfig) -> list[list[Element]]:
    """Split a narrative block at heading boundaries and on word-count overflow.

    Consecutive headings accumulate until the first content element binds them (so a heading
    always leads its content); a new heading after content starts a new chunk.
    """
    groups: list[list[Element]] = []
    buffer: list[Element] = []
    buffer_tokens = 0
    for el in els:
        el_tokens = _count_tokens(el.text)
        starts_new_section = _has_content(buffer) and is_heading(el)
        overflows = buffer and buffer_tokens + el_tokens > config.target_tokens
        if starts_new_section or overflows:
            groups.append(buffer)
            buffer, buffer_tokens = [], 0
        buffer.append(el)
        buffer_tokens += el_tokens
    if buffer:
        groups.append(buffer)

    # Merge a trivially small trailing chunk into the previous one (preserving provenance),
    # unless it opens a new section with its own heading.
    if len(groups) >= 2 and not is_heading(groups[-1][0]):
        tail_tokens = sum(_count_tokens(e.text) for e in groups[-1])
        if tail_tokens < config.min_chunk_tokens:
            groups[-2].extend(groups.pop())
    return groups


def _block_heading_path(els: list[Element]) -> list[str]:
    content = [e for e in els if not is_heading(e)]
    if content:
        return list(content[0].heading_path)
    headings = [e for e in els if is_heading(e)]
    if headings:
        return [*headings[-1].heading_path, headings[-1].text]
    return []


def _make_chunk(
    document_id: str, index: int, kind: ChunkKind, els: list[Element], config: ChunkConfig
) -> CorpusChunk:
    text = "\n\n".join(e.text for e in els)
    return CorpusChunk(
        chunk_id=chunk_id(document_id, index),
        document_id=document_id,
        chunk_index=index,
        kind=kind,
        heading_path=_block_heading_path(els),
        text=text,
        element_ids=[e.element_id for e in els],
        page_start=min(e.page_number for e in els),
        page_end=max(e.page_number for e in els),
        token_count=_count_tokens(text),
        chunk_config_version=config.version,
    )


def chunk_document(document: CanonicalDocument, config: ChunkConfig) -> list[CorpusChunk]:
    """Chunk a canonical document into deterministic, provenance-preserving corpus chunks."""
    elements = sorted(document.elements, key=lambda e: e.reading_order)
    blocks = _attach_context(_raw_blocks(elements))

    chunks: list[CorpusChunk] = []
    index = 0
    for kind, els in blocks:
        groups = [els] if kind in ("procedure", "table") else _split_narrative(els, config)
        for group in groups:
            if not group:
                continue
            chunks.append(_make_chunk(document.document_id, index, kind, group, config))
            index += 1
    return chunks
