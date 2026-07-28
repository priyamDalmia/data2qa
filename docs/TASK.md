# Current Task — M1-S2 Ingestion Quality Gate

**Status:** Draft
**Depends on:** M1-S1

## Objective

Detect extraction regressions before using the corpus for QA generation.

## Scope

- Add a small self-authored or redistribution-safe golden PDF containing:
  - heading hierarchy;
  - troubleshooting table;
  - numbered procedure;
  - warning;
  - note;
  - page transition.
- Define expected structural assertions rather than snapshotting every character.
- Generate a quality report with:
  - declared and represented pages;
  - elements by type;
  - empty-page flags;
  - low-text-density flags;
  - warnings/procedures/tables detected;
  - invalid reading-order references;
  - extraction confidence summary when available.

## Acceptance criteria

- [ ] Golden PDF provenance and licence are documented.
- [ ] Tests fail when a critical warning, procedure, or table disappears.
- [ ] Tests tolerate non-semantic extraction differences.
- [ ] Quality report is machine-readable JSON.
- [ ] No VLM fallback or manual correction UI is added.

## Exit gate

The selected real manual and golden fixture pass the documented quality thresholds.
