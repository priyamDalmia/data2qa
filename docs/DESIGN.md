# Design: Ontology-Guided Synthetic QA Generation

**Status:** Draft v0.2
**Project type:** Academic research prototype
**Primary objective:** Compare synthetic QA generation methods for industrial troubleshooting manuals.

## 1. Main Research objective

Compare:

1. direct document-to-QA generation;
2. semantic knowledge-graph generation through a pinned Ragas adapter;
3. custom ontology-guided generation.

The comparison concerns intrinsic **dataset quality for training and evaluation**, capability coverage, generation efficiency, and downstream context-grounded QA performance.

## 2. Confirmed principles

- Each document is first extracted and transformered to a universal canonical representation.
- All methods then consume the same canonical document representation.
- Every released QA links to source evidence.
- Retrieval, context-grounded reasoning, and closed-book QA are separate tracks.
- External tools remain behind adapters.
- Experiments use versioned configurations and immutable run manifests.
- Operational simplicity takes precedence over pipeline sophistication.

## 3. Initial hypotheses

- Direct generation will be fluent but comparatively shallow, redundant, or unsupported.
- Semantic-graph generation will improve diversity and multi-hop coverage but may blur troubleshooting semantics.
- Ontology guidance will improve fault–symptom–cause–action coverage and provenance.
- Ontology-guided data will most improve diagnostic and reverse-direction reasoning.
- Graph-derived semantics plus controlled paraphrasing will outperform templates or unconstrained generation alone.

## 4. Scope

### Included

- PDF and image manuals.
- Structured extraction and OCR where needed.
- Canonical corpus construction.
- Direct, Ragas-based, and ontology-guided QA methods.
- Evidence-grounded validation.
- Dataset versioning.
- Retrieval and answer-generation benchmarking.

### Excluded initially

- Production services.
- Distributed infrastructure.
- Real-time ingestion.
- Enterprise graph databases.
- Retriever fine-tuning in the first study.
- Foundation-model training.
- Automatic safety certification.
- Multilingual or diagram-dependent QA unless later justified.

## 5. System boundary

```text
manuals
  -> source registry
  -> canonical documents
  -> corpus/chunks
  -> {direct generator | Ragas adapter | ontology graph + generator}
  -> common QA records
  -> validation and deduplication
  -> versioned dataset release
  -> separate benchmark repository
```

## 6. Method comparison

### Method A — Direct LLM

Use the same canonical chunks as other methods. Prefer two stages:

1. identify candidate facts and evidence;
2. construct schema-valid QAs.

### Method B — Semantic graph

A version-pinned Ragas adapter converts canonical chunks, saves intermediate graphs, controls query distributions, and exports the common QA schema.

### Method C — Ontology-guided

Use a minimum viable troubleshooting ontology. Select valid graph paths, create canonical semantic QAs, optionally paraphrase them, and verify relation preservation.

## 7. Minimum viable ontology

### Classes

ProductModel, Component, Fault, Symptom, Cause, DiagnosticCheck, CorrectiveAction, Procedure, ProcedureStep, SafetyConstraint, ExpectedOutcome.

### Relations

hasComponent, hasFault, hasSymptom, causedBy, diagnosedBy, resolvedBy, hasStep, precedes, hasSafetyConstraint, producesOutcome, appliesToModel.

Expand only when a competency question cannot be represented.

## 8. QA taxonomy

- information lookup;
- procedure retrieval;
- troubleshooting;
- sequential reasoning;
- conditional reasoning;
- reverse-direction reasoning.

Every QA records type, direction, answer format, hop count, and evidence.

## 9. Validation layers

1. deterministic schema and reference checks;
2. evidence and condition-preservation checks;
3. model-based judging;
4. exact, near, semantic, answer/evidence, and graph-path deduplication;
5. leakage checks;
6. stratified human review.

Judge-model scores are measurements, not ground truth.

## 10. Dataset splitting

Prefer:

1. product family;
2. product model;
3. manual;
4. section only as a last resort.

Do not randomly split QAs from the same source.

## 11. Evaluation tracks

### Retrieval

Recall@k, MRR, nDCG, evidence-page recall, and evidence-element recall.

### Context-grounded answer generation

Exact match, token F1, typed answer metrics, procedure order, citations, unsupported claims, troubleshooting-specific accuracy, and safety preservation.

### Closed-book QA

Secondary track only; interpret as memorisation/internalised reasoning, not retrieval.

## 12. Reproducibility

A run identifier derives from:

- source-manifest hash;
- code commit;
- configuration hash;
- prompt versions;
- model identifiers;
- ontology version;
- random seed.

Store the complete resolved configuration and output manifest with each run.

## 13. Implementation order

1. canonical models, provenance, deterministic identifiers;
2. source registration and golden fixture;
3. one-manual ingestion adapter;
4. structure-aware chunking;
5. direct-generation baseline;
6. shared validation;
7. Ragas adapter;
8. minimum ontology and constrained extraction;
9. ontology path generation and paraphrasing;
10. release packaging;
11. downstream benchmark and SFT.

## 14. Open decisions

- manual licences and derived-data redistribution;
- initial product families and scale;
- expert-review availability;
- compute and model providers;
- common generator requirement;
- primary downstream track;
- retriever scope;
- public evidence text;
- safety sensitivity;
- annotation budget;
- multimodal scope.

Implementation should not block on every open decision. Record assumptions explicitly and avoid irreversible choices.
