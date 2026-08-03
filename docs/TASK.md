# Next Task — M2-S1 Common QA Contract

**Status:** Planned (awaiting approval to implement)
**Depends on:** M1-S3 (complete)

## Objective

Define and validate the method-independent QA record before calling an LLM. This is the
schema every generator (Direct / Ragas / ontology) must emit, so it is fixed before M2-S2.

## Scope

- Implement typed enums and `QARecord`.
- Add deterministic QA identifiers.
- Validate document, chunk, element, and page references against a corpus.
- Add manually authored fixtures for:
  - information lookup;
  - procedure;
  - troubleshooting;
  - reverse-direction reasoning.
- Generate JSON Schema from the Pydantic source of truth.

## Minimum validation

- evidence is non-empty;
- references exist;
- pages agree with evidence elements;
- QA type and answer format are supported;
- hop count and graph path are consistent when present;
- accepted records contain generator/prompt metadata or explicit `human` provenance;
- split and group ID are present.

## Exit gate

At least one manually authored QA travels through:

```text
corpus -> QA validation -> JSONL export -> reload
```

No model call is permitted in this task.

## Assumptions

- Operates purely on an already-validated `CanonicalDocument` plus its `chunks.jsonl`
  (offline, deterministic; no model call, no new dependency).
- The reference corpus for fixtures is the committed golden chunking fixture
  (`doc_chunkgolden01`): `tests/fixtures/chunking/canonical_document.json` chunked with
  `configs/chunking/default.yaml`.
- Split assignment logic is deferred to M2-S3; M2-S1 only requires `split` and `group_id`
  to be present (the contract), not to compute partitions.
- `graph_path` is an optional field now (ontology paths arrive in M4); its consistency is
  only checked when present.

## Design decisions (resolved)

- **AnswerFormat vocabulary (minimal typed set):** `short_text`, `boolean`, `numeric`,
  `ordered_steps`, `table`. Extend only when a later method needs a new format.
- **Reference strictness (element-belongs-to-chunk):** an evidence `element_id` must exist
  *and* be a member of its referenced `chunk_id`; enforces chunk↔element provenance.

## Plan

### New package `src/data2qa/qa/`

- **`models.py`** — enums + records, all `ConfigDict(extra="forbid")`:
  - `QAType`: `information_lookup`, `procedure_retrieval`, `troubleshooting`,
    `sequential_reasoning`, `conditional_reasoning`, `reverse_direction_reasoning`.
  - `ReasoningDirection`: `forward`, `reverse`.
  - `AnswerFormat`: `short_text`, `boolean`, `numeric`, `ordered_steps`, `table`.
  - `ProvenanceKind`: `human`, `model`.
  - `EvidenceRef`: `document_id`, `chunk_id`, `element_ids: list[str]` (non-empty),
    `pages: list[int]`.
  - `QAProvenance`: `kind`, optional `model_id`, `prompt_id`, `prompt_version`.
  - `QARecord`: `qa_id`, `qa_type`, `direction`, `answer_format`, `hop_count` (>=1),
    `question`, `answer`, `evidence: list[EvidenceRef]` (non-empty),
    `graph_path: list[str] | None`, `provenance`, `split`, `group_id`,
    `qa_config_version`, `schema_version`.
  - `qa_record_json_schema()`.
- **`src/data2qa/ids.py` (edit)** — add
  `qa_id(question, answer, evidence) -> "qa_<sha16>"`, content-addressed like the existing
  helpers.
- **`corpus.py`** — `Corpus` index built from a canonical document + its `chunks.jsonl`
  (`document_id`, element -> page map, `chunk_id` -> member `element_ids`);
  `load_corpus(canonical_path, chunks_path)`.
- **`validation.py`** — `validate_qa(record, corpus) -> list[str]` with one check per
  "Minimum validation" bullet: non-empty evidence; document/chunk resolve and each
  `element_id` is a member of its `chunk_id`; `pages` equal the referenced elements' page
  numbers; enum-supported type & format; `hop_count == len(graph_path) - 1` when
  `graph_path` present; provenance completeness (`human`, or `model` with `model_id` +
  `prompt_id`); `split` and `group_id` non-empty; `qa_id` equals recomputed derivation.
  Plus `validate_records`.
- **`export.py`** — `write_qa_jsonl` / `load_qa_jsonl` (deterministic sorted-key JSONL,
  round-trips).

### Config, schema, CLI, fixtures

- `configs/qa/default.yaml` — `qa_config_version`, `schema_version` (params in config).
- `schemas/qa_record.schema.json` — committed generated schema; a test keeps it current.
- CLI `qa-validate --canonical <json> --chunks <jsonl> --qa <dir-or-jsonl> --out <dir>` —
  loads corpus, validates, writes `qa.jsonl` + `validation_report.json` +
  `run_manifest.json` (commit, config hash+version, source hash, counts, seed, output
  location); non-zero exit on any failure. Follows the existing subcommand + `_LOAD_ERRORS`
  pattern.
- `tests/fixtures/qa/*.json` — 4 hand-authored QAs (information lookup, procedure,
  troubleshooting, reverse-direction) referencing `doc_chunkgolden01`.

### Reused

`load_canonical_document`, `CorpusChunk`, `sha256_text`, the git-commit / run-manifest /
JSON-writing and JSONL patterns from `ingestion/` and `chunking/`, CLI dispatch +
`_LOAD_ERRORS`.

**No new dependencies; no model call.**

## Files affected

- New: `src/data2qa/qa/{__init__,models,corpus,validation,export}.py`,
  `configs/qa/default.yaml`, `schemas/qa_record.schema.json`,
  `tests/fixtures/qa/*.json`, `tests/test_qa.py`.
- Edit: `src/data2qa/ids.py` (+`qa_id`), `src/data2qa/__main__.py` (+`qa-validate`).

## Acceptance tests (`tests/test_qa.py`)

- The 4 hand-authored fixtures validate clean against the golden corpus.
- Targeted invalid cases each surface exactly the expected failure: empty evidence;
  dangling element ref; element not a member of its chunk; page/element mismatch; `model`
  provenance missing `prompt_id`; missing `split`/`group_id`; tampered `qa_id`; `graph_path`
  inconsistent with `hop_count`.
- Committed `schemas/qa_record.schema.json` equals `qa_record_json_schema()`.
- **Exit gate:** corpus -> validate -> `qa.jsonl` export -> reload yields records identical
  to the originals.

## Verification

```bash
uv run --extra dev ruff check .
uv run --extra dev pytest -q
uv run data2qa qa-validate \
  --canonical tests/fixtures/chunking/canonical_document.json \
  --chunks <chunks.jsonl from `data2qa chunk`> \
  --qa tests/fixtures/qa \
  --out outputs/qa/demo
```

Expected: tests green (incl. schema-currency and exit-gate round-trip); the CLI validates
the fixtures and writes `qa.jsonl` + `validation_report.json` + `run_manifest.json`.

## Open questions to record (not solved here)

- `qa_type` vs `answer_format` compatibility matrix (e.g. troubleshooting -> `ordered_steps`)
  is not enforced yet; add if a method produces mismatches.
- `hop_count`/`graph_path` semantics are provisional until the ontology (M4) fixes edge
  meaning.
- Split assignment (product family/model/manual per DESIGN §10) is deferred to M2-S3.
