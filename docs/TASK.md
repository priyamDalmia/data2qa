# Current Task — M0-S1 Canonical Provenance Slice

**Status:** Ready
**Milestone:** 0 — protocol and scaffolding
**Iteration:** 1

## Objective

Create the smallest executable foundation:

```text
golden canonical JSON -> Pydantic validation -> deterministic summary
```

## Acceptance criteria

- [ ] A canonical document model validates document metadata, elements, and provenance.
- [ ] Document, element, and chunk identifiers can be derived deterministically.
- [ ] A golden troubleshooting fixture exists under `tests/fixtures/golden/`.
- [ ] The CLI validates the fixture and prints document ID, element count, and page count.
- [ ] Tests cover deterministic IDs, invalid page references, and valid fixture loading.
- [ ] No OCR, model API, graph, generation, or publishing dependency is introduced.
- [ ] `uv run pytest` passes.
- [ ] `uv run data2qa validate-fixture tests/fixtures/golden/canonical_document.json` succeeds.

## Out of scope

- PDF extraction.
- Docling integration.
- Chunking.
- QA generation.
- Ontology extraction.
- RDF serialisation.
- Ragas.
- Remote services.
- Dataset release.

## Design questions to record, not solve

- Which fields are mandatory for all manuals?
- How should bounding boxes be normalised?
- How should tables and merged cells be represented?
- Should element IDs include extractor version?
