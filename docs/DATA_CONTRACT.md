# Data Contract

## Canonical document

Required document metadata:

- stable `document_id`;
- source filename;
- SHA-256 source hash;
- language;
- page count;
- extractor name and version;
- extraction configuration hash.

Each element contains:

- stable `element_id`;
- parent `document_id`;
- page number;
- element type;
- original text;
- optional cleaned text;
- reading order;
- optional heading path;
- optional parent element;
- optional bounding box;
- extraction confidence.

## Provenance invariants

- Page numbers are one-based and do not exceed `page_count`.
- Every element belongs to exactly one document.
- Cleaned text never replaces original text.
- Derived chunks and QAs reference stable upstream identifiers.
- IDs are deterministic for unchanged inputs and algorithms.
