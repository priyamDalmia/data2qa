# Next Task — M2-S2 Direct-Generation Baseline

**Status:** Planned (awaiting approval to implement)
**Depends on:** M2-S1 (complete)

## Objective

Generate a small, traceable Method A development dataset from the shared corpus.

## Minimal design

- One provider/model adapter.
- One versioned prompt family.
- Two stages:
  1. candidate fact identification;
  2. QA construction.
- Structured outputs validated immediately.
- One small configuration and one fixed seed.
- Evidence element IDs supplied to and returned by the generator.
- All requests and responses logged without secrets.

## Initial run size

Use one or two manuals and a small cap such as 20–50 candidate QAs. This is an engineering
validation run, not the research comparison.

## Acceptance criteria

- [ ] Model SDK is isolated behind an adapter.
- [ ] Prompt files have content hashes.
- [ ] Generator model revision and parameters are recorded.
- [ ] Failures/retries are explicit.
- [ ] Invalid records are retained separately, not silently discarded.
- [ ] Generated QAs conform to the common schema.
- [ ] Generation can be resumed without duplicating successful records.
- [ ] Cost/token usage is recorded when the provider exposes it.
- [ ] No judge model is added.

## Exit gate

A small direct-generation run produces traceable QA records that can be manually reviewed.

## Assumptions

- Consumes the M2-S1 corpus (canonical document + `chunks.jsonl`) and emits `QARecord`s that
  pass `data2qa.qa.validation.validate_qa`. No change to the QA contract.
- No new dependency: `anthropic>=0.40` and `openai>=1.40` are already pinned; secrets load
  from `.env` via `python-dotenv` (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`).
- Default tests run offline against a `FakeGenerator`; a live smoke test is opt-in
  (`RUN_LLM=1` + a provider key), mirroring the `RUN_DOCLING` pattern.

## Design decisions (resolved)

- **Two provider adapters:** OpenAI *and* Anthropic, both behind one `StructuredGenerator`
  protocol; a `provider` config field selects one. Each SDK is imported lazily inside its own
  adapter so importing the package never requires either SDK.
- **Cheapest/fastest default model per provider** (configurable in `direct.yaml`, not source):
  Anthropic `claude-haiku-4-5`; OpenAI `gpt-4o-mini`. The resolved model revision returned by
  the API is recorded per run.
- **Native structured output per provider:** Anthropic tool-use (forced tool schema); OpenAI
  JSON-schema response format. The adapter returns a payload already parsed and validated
  against the stage's Pydantic schema, so the pipeline is provider-agnostic.

## Plan

### New package `src/data2qa/generation/`

- **`adapter.py`** — the LLM boundary (the only place `anthropic`/`openai` are imported,
  lazily inside each adapter):
  - `LLMRequest` (system, user prompt, output schema, `max_tokens`, temperature, seed) and
    `LLMResponse` (validated `payload: dict`, raw text, `usage` in/out tokens, `stop_reason`,
    resolved `model_revision`) dataclasses.
  - `StructuredGenerator` Protocol: `generate(request) -> LLMResponse`.
  - `AnthropicGenerator` and `OpenAIGenerator` concrete adapters (env-based keys, never logged).
  - `FakeGenerator` for offline deterministic tests.
  - `build_generator(config)` factory selecting the provider.
- **`prompts.py` + `prompts/direct/*.md`** — versioned prompt family; `load_prompt(name)`
  returns text + SHA-256 content hash + id. Stage-1 (`stage1_candidates`) and stage-2
  (`stage2_qa`) templates plus a `system` prompt live on disk, not in source.
- **`config.py`** — `GenerationConfig` (`extra="forbid"`): `provider`, `model`, `temperature`,
  `max_tokens`, `seed`, `prompt_family_version`, `max_candidates`, `max_retries`, default
  `split`/`group_id` policy; `resolved()`, `config_hash()`, `load_generation_config`.
- **`schemas.py`** — stage outputs (`extra="forbid"`): `CandidateFact` (chunk_id, claim,
  supporting `element_ids`) and `GeneratedQA` (question, answer, qa_type, direction,
  answer_format, hop_count, evidence element_ids, optional graph_path). A completion step maps
  `GeneratedQA` -> `QARecord` with computed `qa_id`,
  `provenance(kind=model, model_id, prompt_id, prompt_version)`, `split`, `group_id`, and the
  config version.
- **`pipeline.py`** — `run_direct_generation(canonical_path, chunks_path, config, generator,
  output_dir)`:
  1. Load corpus (reuse `qa.corpus.load_corpus`); iterate chunks in deterministic order,
     capped at `max_candidates`.
  2. Stage 1: per chunk, request candidate facts (structured) grounded in the chunk's
     element ids.
  3. Stage 2: per candidate, request a schema-valid QA; complete it into a `QARecord`.
  4. Validate immediately: valid -> `qa.jsonl`; invalid -> `rejected.jsonl` with reasons
     (retained, not discarded).
  5. Explicit, bounded retries on transient errors; every attempt logged to `requests.jsonl`
     with the key redacted (model revision, usage tokens, stop_reason, latency).
  6. Resumable: skip candidates whose deterministic `qa_id` is already accepted (idempotent
     append).
  7. `run_manifest.json`: commit, config hash, prompt-family version + prompt content hashes,
     provider + resolved model revision, seed, source hash, corpus paths, counts
     (candidates/accepted/rejected), token/cost totals, output location.
- **CLI** `generate-direct --canonical <json> --chunks <jsonl> --out <dir>
  [--config configs/generation/direct.yaml] [--limit N]`, following the existing subcommand +
  `_LOAD_ERRORS` pattern; builds the real generator via `build_generator`.

### Config, prompts, tests

- `configs/generation/direct.yaml` (provider, per-provider default model, params).
- `prompts/direct/{system,stage1_candidates,stage2_qa}.md`.
- `tests/test_generation.py` (offline `FakeGenerator`): adapter boundary holds (importing the
  package imports neither SDK); two-stage flow yields schema-valid `QARecord`s that pass
  `validate_qa` against the golden corpus; invalid stage-2 output routes to `rejected.jsonl`;
  prompt content hashes recorded in the manifest; provenance + deterministic `qa_id` stamped;
  a second run over the same inputs adds no duplicate accepted records; `requests.jsonl`
  contains no API key; token totals recorded. Opt-in live smoke test guarded by `RUN_LLM=1` +
  a provider key.

### Reused

`qa.models`/`compute_qa_id`, `qa.validation`, `qa.corpus`, `qa.export.write_qa_jsonl`, the
config-hash / run-manifest / git-commit / JSON-writing patterns, CLI dispatch + `_LOAD_ERRORS`.

**No new dependency; no judge model.**

## Files affected

- New: `src/data2qa/generation/{__init__,adapter,prompts,config,schemas,pipeline}.py`,
  `configs/generation/direct.yaml`, `prompts/direct/{system,stage1_candidates,stage2_qa}.md`,
  `tests/test_generation.py`.
- Edit: `src/data2qa/__main__.py` (+`generate-direct`).

## Acceptance tests (`tests/test_generation.py`)

- Importing `data2qa.generation` triggers no `anthropic`/`openai` import (adapter boundary).
- `FakeGenerator` two-stage run produces `QARecord`s that validate clean against the golden
  corpus and are written to `qa.jsonl`.
- A malformed / unsupported stage-2 output is written to `rejected.jsonl` with reasons and is
  absent from `qa.jsonl`.
- Prompt content hashes and provider/model revision appear in `run_manifest.json`.
- Re-running over identical inputs produces no duplicate accepted `qa_id`s (resumable).
- `requests.jsonl` never contains the API key; token usage totals are recorded.

## Verification

```bash
uv run --extra dev ruff check .
uv run --extra dev pytest -q
# live smoke (opt-in):
RUN_LLM=1 uv run data2qa generate-direct \
  --canonical tests/fixtures/chunking/canonical_document.json \
  --chunks <chunks.jsonl> --out outputs/generation/demo --limit 5
```

Expected: tests green (offline); with a key + `RUN_LLM=1`, a small run writes `qa.jsonl`,
`rejected.jsonl`, `requests.jsonl`, and `run_manifest.json` with full provenance.

## Open questions to record (not solved here)

- Cheapest/fastest OpenAI model id may change; kept in config so it is a one-line update.
- Prompt-family design (few-shot vs zero-shot, per-`qa_type` templates) is minimal here and
  will be revisited when quality is measured (M2-S3 review, DESIGN.md §9).
- Cost accounting depends on provider-exposed usage fields; recorded when available, otherwise
  left null.
