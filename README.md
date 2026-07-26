# data2qa-factory

Research pipeline for producing traceable synthetic QA datasets from industrial maintenance related documents (like product manuals, trobuleshooting manuals, FEMA, etc).

## Current scope

The first implementation establishes:

- canonical document models;
- source provenance;
- a manually inspected golden fixture;
- schema validation;
- one verification command.

It deliberately excludes OCR, LLM calls, graph construction, Ragas, dataset publication, and training.

## Setup

```bash
uv sync --extra dev
uv run pytest
uv run data2qa validate-fixture tests/fixtures/golden/canonical_document.json
```

## Commands

```bash
make test
make check
make validate-fixture
```

## Workflow

1. Read `DESIGN.md`.
2. Read `TASK.md`.
3. Plan before editing.
4. Implement one testable slice.
5. Run verification commands.
6. Record meaningful experiments in `EXPERIMENTS.md`.
7. Commit a known-good state.

See `docs/WORKFLOW.md`.
