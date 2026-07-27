# Current Task — M0-S2 Source Registry and Rights Metadata

**Status:** Ready
**Milestone:** 0 — research protocol and scaffolding
**Depends on:** M0-S1 Canonical Provenance Slice
**Target duration:** One small implementation iteration

## Objective

The goal is to create the first PDF paser (go from soruce to a canonical document, with the extracted content).

```text
manual file + explicit metadate
    -> pre-steps (provenance management)
    -> extracted content (for chunking and further use)
```

## Scope

- Add Docling behind a `DocumentConverter` adapter.
- Pin the resolved Docling version in `uv.lock`.
- Read a source record from the manifest.
- Produce:
  - `canonical_document.json`;
  - human-readable Markdown;
  - resolved run configuration;
  - extraction report;
  - run manifest.
- Record extractor name, version, source hash, configuration hash, and page provenance.
- Support one PDF at a time.
- Standard extraction first; OCR is a configurable fallback.

## Acceptance criteria

- [ ] One registered manual converts through a CLI command.
- [ ] Output validates against `CanonicalDocument`.
- [ ] Every element has a source page.
- [ ] Original and cleaned text remain separate.
- [ ] Re-running unchanged input/config produces equivalent semantic output.
- [ ] Failure produces a non-zero exit and diagnostic report.
- [ ] Docling imports exist only inside the adapter boundary.
- [ ] No chunking or QA generation is added.

## Suggested CLI

```bash
uv run data2qa ingest   --manifest data/source_manifest.json   --document-id <id>   --config configs/ingestion/default.yaml
```

## Exit gate

One legally usable, representative manual is converted and manually inspected.
