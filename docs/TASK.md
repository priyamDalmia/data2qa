# Next Task — M1-S3 Structure-Aware Chunking

**Status:** Draft
**Depends on:** M1-S2

## Objective

Create deterministic, provenance-preserving chunks from canonical documents.

## Required invariants

- Keep headings with their content.
- Keep procedure steps in order.
- Keep warnings and cautions with the qualified procedure or section.
- Keep troubleshooting table rows with their column headings.
- Preserve ordered element IDs and page ranges.
- Do not use embeddings or an LLM.

## Acceptance criteria

- [ ] Typed `CorpusChunk` model and generated JSON Schema exist.
- [ ] Chunk IDs are deterministic.
- [ ] Chunk configuration is versioned.
- [ ] Normal narrative target size is configurable.
- [ ] Complete procedures may exceed the normal target.
- [ ] Golden tests cover procedure, warning, and table preservation.
- [ ] JSONL export works; Parquet may be added only if needed.
- [ ] No retrieval index is built.

## Exit gate

The golden manual and one real manual produce manually acceptable chunks with complete provenance.
