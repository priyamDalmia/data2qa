`IGNORE THIS FILE, PERSONAL use only`


M1-S1: Single-manual ingestion

1. Purpose of this milestone

M1-S1 should implement one narrow transformation:

registered source PDF
        +
versioned ingestion configuration
        ↓
Docling conversion
        ↓
canonical document
        +
reproducibility artifacts

The goal is not yet to build a complete ingestion system. It is to prove that one representative manual can be converted into your own stable CanonicalDocument format while preserving page-level provenance.

At completion, you should be able to answer:

* Which exact source bytes were processed?
* Which Docling version and configuration processed them?
* What structured elements were extracted?
* Which page produced each element?
* Can the conversion be rerun?
* Can the resulting canonical JSON pass your Pydantic validation?
* What extraction problems were observed?

⸻

2. Inputs

M1-S1 needs three inputs.

2.1 Registered source record

The source must already exist in your source manifest:

{
  "document_id": "doc_a7f092ef86ca1234",
  "source_filename": "pump_manual.pdf",
  "source_hash": "a7f092ef86ca...",
  "media_type": "application/pdf",
  "file_size_bytes": 4839201,
  "product_family": "industrial-pump",
  "product_model": "PX-100",
  "language": "en",
  "source_access": "private",
  "redistribution_status": "unknown"
}

This record represents the registered source identity.

2.2 Local source file

The manifest should not need to contain a private machine-specific path such as:

/Users/priyam/Documents/manuals/pump_manual.pdf

Instead, provide the local path at runtime:

uv run data2qa ingest \
  manuals/pump_manual.pdf \
  --manifest data/source_manifest.json \
  --config configs/ingestion/standard.yaml

Before conversion, the program should recalculate the file hash and confirm:

actual_hash == source_record.source_hash

This prevents accidentally processing a revised or different manual under an existing document ID.

2.3 Versioned ingestion configuration

The conversion settings must come from a committed configuration file rather than hidden defaults.

For example:

schema_version: "1"
pipeline:
  type: standard
  do_ocr: false
  do_table_structure: true
  generate_page_images: false
  generate_picture_images: false
  enable_remote_services: false
limits:
  max_num_pages: 500
  max_file_size_bytes: 104857600
  document_timeout_seconds: 600
output:
  root_dir: outputs/ingestion
  export_docling_json: true
  export_markdown: true

Docling’s standard PDF pipeline supports OCR, layout processing, table-structure extraction, page-image generation and picture extraction through PdfPipelineOptions. Its converter also supports page and file-size limits.

⸻

3. Expected processing flow

Step 1: Resolve and verify the source

The ingestion service should:

1. Load the source manifest.
2. Find the SourceDocument.
3. Confirm the local file exists.
4. Confirm it is a PDF.
5. Recalculate its SHA-256 hash.
6. Confirm the hash matches the registered source.
7. Reject the run if it does not match.

Conceptually:

source_record = manifest.get(document_id)
actual_hash = sha256_file(source_path)
if actual_hash != source_record.source_hash:
    raise SourceHashMismatchError(...)

Do this before Docling is called.

⸻

Step 2: Resolve and hash the configuration

Load the YAML configuration into a Pydantic model:

config = IngestionConfig.model_validate(yaml.safe_load(config_path.read_text()))

Then serialise it canonically and calculate:

config_hash = stable_hash(config.model_dump(mode="json"))

Store both:

* the original configuration path;
* the fully resolved configuration;
* the resulting configuration hash.

This matters because configuration defaults can change between library versions.

⸻

Step 3: Create an extraction identity

Your source document_id identifies the original bytes. It does not uniquely identify an extraction result.

The same source can be processed multiple ways:

doc_a7f092ef86ca1234
├── Docling version X, OCR disabled
├── Docling version X, OCR enabled
└── Docling version Y, OCR enabled

Therefore, add an extraction-level identifier:

extraction_id = stable_id(
    "ext",
    {
        "document_id": source.document_id,
        "source_hash": source.source_hash,
        "extractor": "docling",
        "extractor_version": docling_version,
        "config_hash": config_hash,
    },
)

Recommended distinction:

document_id   = identity of source bytes
extraction_id = identity of extraction method and configuration
run_id        = identity of this execution attempt

A timestamp should generally be part of run_id, but not extraction_id.

⸻

Step 4: Run Docling through an adapter

Do not call Docling directly from the CLI or canonical models.

Use an adapter boundary:

class DocumentConverter(Protocol):
    def convert(
        self,
        source_path: Path,
        config: IngestionConfig,
    ) -> ConversionOutput:
        ...

Implementation:

class DoclingPdfConverter:
    def convert(
        self,
        source_path: Path,
        config: IngestionConfig,
    ) -> ConversionOutput:
        ...

A simplified current Docling setup looks like:

from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions
from docling.document_converter import DocumentConverter, PdfFormatOption
pipeline_options = PdfPipelineOptions(
    do_ocr=config.pipeline.do_ocr,
    do_table_structure=config.pipeline.do_table_structure,
    generate_page_images=config.pipeline.generate_page_images,
    generate_picture_images=config.pipeline.generate_picture_images,
    enable_remote_services=False,
    document_timeout=config.limits.document_timeout_seconds,
)
converter = DocumentConverter(
    allowed_formats=[InputFormat.PDF],
    format_options={
        InputFormat.PDF: PdfFormatOption(
            pipeline_options=pipeline_options,
        )
    },
)
result = converter.convert(
    source_path,
    raises_on_error=False,
    max_num_pages=config.limits.max_num_pages,
    max_file_size=config.limits.max_file_size_bytes,
)

DocumentConverter.convert() accepts a local path and returns a ConversionResult containing a DoclingDocument and conversion metadata. It can capture failures instead of immediately raising when raises_on_error=False.

⸻

4. OCR policy

For M1-S1, avoid an invisible automatic fallback such as:

try native extraction;
if output looks bad:
    silently enable OCR;
try again

That makes the resulting extraction difficult to interpret.

Instead, use separate explicit configurations:

configs/ingestion/
├── native_pdf.yaml
└── ocr_pdf.yaml

Start with:

pipeline:
  do_ocr: false

If the manual is scanned or native extraction is unusable, run a second explicit experiment:

pipeline:
  do_ocr: true
  ocr_engine: tesseract
  ocr_languages:
    - eng

Docling supports several OCR backends and allows the engine to be set through pipeline options. Its automatic OCR option selects an available engine based on the runtime environment, so using that mode can produce environment-dependent behaviour unless the resolved engine is recorded.

For reproducibility:

* Prefer an explicitly selected OCR engine.
* Record the OCR engine and version.
* Record language settings.
* Keep OCR-disabled and OCR-enabled outputs as separate extraction runs.
* Do not overwrite the first run.

⸻

5. Mapping Docling into CanonicalDocument

Docling’s DoclingDocument is an external-library model. It should not become your project’s persistent data contract.

Use a mapper:

DoclingDocument
      ↓
DoclingCanonicalMapper
      ↓
CanonicalDocument

Suggested interface:

class CanonicalDocumentMapper(Protocol):
    def map(
        self,
        source: SourceDocument,
        extraction: ConversionOutput,
        context: ExtractionContext,
    ) -> CanonicalDocument:
        ...

Document-level mapping

Canonical field	Source
document_id	SourceDocument.document_id
source_filename	SourceDocument.source_filename
source_hash	SourceDocument.source_hash
product_family	SourceDocument
product_model	SourceDocument
manufacturer	SourceDocument
language	SourceDocument
page_count	Docling output
extractor_name	Constant: docling
extractor_version	Installed package version
extraction_config_hash	Resolved configuration hash
extraction_id	Derived extraction identity
elements	Docling-to-canonical mapping

Docling’s document model provides page count and structured document elements and can export Markdown, text and serialised document representations.

Element-level mapping

Each Docling item should become a canonical element:

DocumentElement(
    element_id=...,
    document_id=source.document_id,
    page_number=...,
    element_type=...,
    text=...,
    cleaned_text=...,
    heading_path=...,
    reading_order=...,
    parent_element_id=...,
    bounding_box=...,
    confidence=...,
)

Initial label mapping might be:

Docling concept	Canonical type
document title	title
section heading	heading
text/paragraph	paragraph
list item	list_item
table	table
picture	figure
caption	caption
page header	header
page footer	footer

Be conservative with:

* procedure_step;
* warning;
* caution;
* note.

Only use these labels when Docling provides sufficient structural evidence. Do not use an LLM in M1-S1 to semantically classify ordinary paragraphs.

Unknown labels should not crash the conversion. Either map them to a generic element type or retain their original Docling label in metadata:

source_label="formula"

⸻

6. Original text versus cleaned text

M1-S1 should perform little or no semantic cleaning.

Store:

text = exact extracted text
cleaned_text = minimally normalised text

Safe initial cleaning includes:

* Unicode normalisation;
* consistent line endings;
* removal of null characters;
* conservative whitespace normalisation.

Do not yet:

* rewrite OCR errors;
* merge procedure steps;
* remove warnings;
* infer missing headings;
* paraphrase content;
* resolve abbreviations;
* convert fault/cause/action text into ontology entities.

Those operations would make it difficult to distinguish extraction quality from downstream normalisation.

⸻

7. Output directory

A successful run should create a self-contained output directory:

outputs/ingestion/
└── ext_3ac42f821be812fa/
    ├── canonical_document.json
    ├── document.md
    ├── docling_document.json
    ├── extraction_report.json
    ├── resolved_config.yaml
    └── run_manifest.json

canonical_document.json

Your stable project representation:

{
  "document_id": "doc_a7f092ef86ca1234",
  "extraction_id": "ext_3ac42f821be812fa",
  "source_hash": "...",
  "page_count": 84,
  "extractor_name": "docling",
  "extractor_version": "...",
  "extraction_config_hash": "...",
  "elements": []
}

document.md

Human-readable inspection artifact.

Docling directly supports Markdown export through DoclingDocument.export_to_markdown().

docling_document.json

Preserve Docling’s native output for debugging and future remapping.

This is important because your mapping logic may improve later. Retaining the native structured output can allow you to regenerate your canonical representation without rerunning the expensive extraction stage. Docling supports serialising and loading its document representation from JSON.

extraction_report.json

Example:

{
  "status": "success",
  "document_id": "doc_a7f092ef86ca1234",
  "extraction_id": "ext_3ac42f821be812fa",
  "page_count": 84,
  "represented_pages": 84,
  "element_count": 1267,
  "elements_by_type": {
    "heading": 92,
    "paragraph": 863,
    "list_item": 121,
    "table": 37,
    "warning": 8
  },
  "warnings": [],
  "conversion_errors": [],
  "started_at": "...",
  "completed_at": "...",
  "duration_seconds": 74.2
}

run_manifest.json

Example:

{
  "run_id": "run_20260727T103012_3ac42f82",
  "document_id": "doc_a7f092ef86ca1234",
  "source_hash": "...",
  "extraction_id": "ext_3ac42f821be812fa",
  "code_commit": "...",
  "extractor": {
    "name": "docling",
    "version": "..."
  },
  "configuration": {
    "path": "configs/ingestion/native_pdf.yaml",
    "hash": "..."
  },
  "outputs": {
    "canonical_document": "canonical_document.json",
    "docling_document": "docling_document.json",
    "markdown": "document.md",
    "report": "extraction_report.json"
  }
}

⸻

8. Status and failure handling

Docling conversion results expose statuses including success, partial_success and failure, together with errors and timing information.

Define your own explicit policy:

Docling result	Project behaviour
SUCCESS	Map, validate and publish run artifacts
PARTIAL_SUCCESS	Preserve native output and report, but mark canonical output as review-required
FAILURE	Write diagnostic report and exit non-zero
Exception	Write diagnostic report and exit non-zero
Canonical validation failure	Preserve native output, reject canonical publication

Do not silently treat PARTIAL_SUCCESS as success.

A failed run should still preserve useful diagnostics:

outputs/ingestion/run_failed_.../
├── resolved_config.yaml
├── run_manifest.json
└── extraction_report.json

Write outputs into a temporary directory first:

outputs/ingestion/.tmp_run_123/

Then rename it only after all required artifacts have been written and validated. This prevents incomplete directories from appearing successful.

⸻

9. Recommended code structure

src/data2qa/
├── ingestion/
│   ├── __init__.py
│   ├── config.py
│   ├── service.py
│   ├── result.py
│   ├── reporting.py
│   └── adapters/
│       ├── __init__.py
│       └── docling_pdf.py
├── mapping/
│   ├── __init__.py
│   └── docling_to_canonical.py
├── models/
│   ├── source.py
│   └── canonical.py
└── cli.py

Responsibilities:

cli.py
  Parses arguments and prints results.
service.py
  Coordinates source verification, conversion, mapping and exports.
docling_pdf.py
  Contains all Docling imports and Docling-specific configuration.
docling_to_canonical.py
  Converts external Docling models into project models.
reporting.py
  Builds extraction reports.
canonical.py
  Contains only project-owned data contracts.

The service should not need to understand Docling internals:

class IngestionService:
    def ingest(
        self,
        source_path: Path,
        source: SourceDocument,
        config: IngestionConfig,
    ) -> IngestionRun:
        conversion = self.converter.convert(source_path, config)
        canonical = self.mapper.map(source, conversion)
        self.exporter.export(canonical, conversion, config)
        return ...

⸻

10. CLI behaviour

Suggested command:

uv run data2qa ingest \
  manuals/pump_manual.pdf \
  --manifest data/source_manifest.json \
  --config configs/ingestion/native_pdf.yaml

Successful output:

Source verified
document_id: doc_a7f092ef86ca1234
source_hash: a7f092ef86ca...
Conversion completed
status: success
pages: 84
elements: 1267
Canonical validation passed
extraction_id: ext_3ac42f821be812fa
output: outputs/ingestion/ext_3ac42f821be812fa

Failure output:

Source verification failed
Expected SHA-256:
a7f092ef86ca...
Actual SHA-256:
6b91bd13073a...
The local file does not match the registered source.

⸻

11. Testing strategy

Unit tests

Test without processing a large real manual:

* ingestion configuration validation;
* deterministic configuration hash;
* deterministic extraction ID;
* source hash mismatch;
* unsupported media type;
* status handling;
* Docling-label-to-canonical-type mapping;
* page-number mapping;
* heading hierarchy construction;
* parent references;
* output manifest generation;
* canonical validation failure.

Adapter test

Use a tiny redistribution-safe PDF:

tests/fixtures/ingestion/minimal_manual.pdf

It should contain:

* a title;
* one heading;
* two paragraphs;
* one short list;
* a second page.

The test should verify broad structural properties rather than an exact full-document snapshot:

assert canonical.page_count == 2
assert any(e.element_type == ElementType.TITLE for e in canonical.elements)
assert all(1 <= e.page_number <= 2 for e in canonical.elements)

Real-manual smoke test

Do not run a proprietary real manual in the normal test suite.

Use an explicit command:

uv run pytest -m manual_ingestion

or run the CLI directly with the local manual.

⸻

12. Manual inspection checklist

M1-S1 is not complete merely because the JSON validates.

Inspect the Markdown, native Docling JSON and canonical JSON for one representative manual.

Check	Question
Page coverage	Are all expected pages represented?
Reading order	Is multi-column text in the correct order?
Headings	Is the hierarchy recognisable?
Troubleshooting tables	Are rows and column meanings preserved?
Procedures	Are numbered steps present and ordered?
Warnings	Are warning texts present and attached to the correct area?
Captions	Are captions distinguishable from body text?
Headers/footers	Are repeated page decorations identifiable?
OCR	Are scanned pages readable?
Provenance	Does every canonical element have a valid page?
Text preservation	Is the original extracted text retained?

Record the result in an inspection file:

outputs/ingestion/<extraction-id>/manual_review.md

Example:

# Manual inspection
## Result
Review required.
## Observations
- Headings and normal paragraphs are extracted correctly.
- Troubleshooting table on page 42 has merged cause/action columns.
- Warning on page 17 is present but classified as a paragraph.
- Page 63 appears to require OCR.
## Decision
Proceed to M1-S2 with table and warning extraction as golden quality requirements.

⸻

13. What M1-S1 must not implement

Do not add:

* chunking;
* BM25 or FAISS;
* ontology entities;
* fault/cause/action extraction;
* LLM-based cleaning;
* Ragas;
* QA generation;
* repeated-header removal heuristics;
* semantic table interpretation;
* VLM fallback;
* batch processing;
* remote API services;
* Hugging Face publication.

Docling can explicitly permit remote services, but that permission is disabled by default. Keep it disabled for this milestone.

⸻

14. Definition of done

M1-S1 is complete when:

one registered real PDF
    ↓
hash verified against source manifest
    ↓
processed through pinned Docling
    ↓
native Docling output retained
    ↓
mapped into CanonicalDocument
    ↓
Pydantic validation passed
    ↓
Markdown and extraction report generated
    ↓
output manually inspected

The milestone should end with a known limitation list, not a claim that extraction is solved.

The next milestone, M1-S2, converts those observed limitations into measurable golden-document and extraction-quality tests.
