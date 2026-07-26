# Project purpose

This is a small academic research prototype comparing synthetic QA generation methods over industrial troubleshooting manuals.

Optimise for:

1. correctness;
2. traceability;
3. reproducibility;
4. simple experiments;
5. small, reviewable changes.

Do not optimise for production scale.

# Required context

Before non-trivial work, read:

- docs/`DESIGN.md`
- docs/`TASK.md`
- docs/`DATA_CONTRACT.md`

Treat hypotheses, provisional decisions, and open questions as unresolved.

# Working method

For each task:

1. Inspect relevant files.
2. State assumptions.
3. Propose a small plan.
4. Identify acceptance tests.
5. Implement only approved scope.
6. Run documented verification commands.
7. Summarise changed files, test results, and new design questions.

Do not mix design changes and implementation changes unless explicitly requested.

# Engineering constraints

- Prefer plain functions and typed data models over frameworks.
- Avoid speculative abstractions.
- Do not add infrastructure not required by `DESIGN.md` (and to some extent `TASK.md`).
- Keep method-specific libraries behind adapters.
- Preserve original source text and provenance.
- Never accept a QA without evidence references.
- Never split individual QAs randomly across dataset partitions.
- Do not hide experimental parameters in source code.
- Do not overwrite previous experiment records or outputs.
- Keep secrets in environment variables; never commit them.

# Reproducibility

Every meaningful run records:

- code commit;
- configuration;
- source-manifest hash;
- model and prompt identifiers when applicable;
- random seed;
- output location;
- validation summary.

The committed `uv.lock` becomes the environment definition after dependencies are resolved.

# Commands

```bash
uv run pytest
uv run ruff check .
uv run data2qa validate-fixture tests/fixtures/golden/canonical_document.json
```
