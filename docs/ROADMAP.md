# Task Roadmap

**Rule:** Only the root `TASK.md` is active. This file is a backlog and sequencing guide.

## Current state

M0-S1 is complete:

```text
golden canonical JSON -> Pydantic validation -> deterministic summary
```

## Near-term path

| ID | Task | Main output | New external dependency | Exit gate |
|---|---|---|---|---|
| M0-S2 | Source registry | Validated source manifest | None | One local manual registered reproducibly |
| M1-S1 | Single-manual ingestion | Canonical JSON from one PDF | Docling | One run produces traceable canonical output |
| M1-S2 | Ingestion quality gate | Quality report and golden regression | None | Critical structures detected reliably |
| M1-S3 | Structure-aware chunking | Deterministic corpus chunks | Token counter/data library if needed | Procedures, warnings, and tables preserved |
| M2-S1 | Common QA contract | Validated QA records and fixtures | None | One manually authored QA validates end-to-end |
| M2-S2 | Direct baseline | Small direct-generation dataset | One model SDK | QAs generated with evidence and run metadata |
| M2-S3 | Validation/review | Accepted set and review export | Optional data library | Reviewable development release created |

## Comparison-method path

| ID | Task | Start only after |
|---|---|---|
| M3-S1 | Pinned Ragas adapter | M2-S3 |
| M3-S2 | Controlled Ragas generation run | M3-S1 |
| M4-S1 | MVP ontology and constrained extraction | M2-S3 |
| M4-S2 | Ontology graph consolidation and validation | M4-S1 |
| M4-S3 | Path-based QA construction | M4-S2 |
| M4-S4 | Controlled paraphrasing and round-trip validation | M4-S3 |
| M5-S1 | Comparable A/B/C development release | M3 and M4 ready |
| M6-S1 | Activate `maintenance-agent` benchmark | M5-S1 |

## Gates

### Gate A — Provenance foundation

Complete after M0-S2.

Required:

- source bytes have deterministic hashes;
- rights metadata is explicit;
- canonical records reference registered source IDs.

### Gate B — Corpus foundation

Complete after M1-S3.

Required:

- one manual converts reproducibly;
- important page structures survive extraction;
- chunking is deterministic and provenance preserving.

### Gate C — First usable dataset

Complete after M2-S3.

Required:

- direct baseline produces common-schema records;
- deterministic validation works;
- a human-review export exists;
- development artifacts are versioned.

### Gate D — Fair method comparison

Complete after M5-S1.

Required:

- all methods consume the same corpus;
- budgets and target distributions are recorded;
- each method exports the same QA schema;
- validation and splitting are shared.

## Stop conditions

Pause implementation and update the design when:

- licensing prevents using evidence or derived text as planned;
- the canonical representation cannot preserve required tables or procedures;
- the available manuals cannot support document-level or family-level splits;
- safety-critical content requires a stronger review protocol;
- a task adds two or more major experimental variables at once.
