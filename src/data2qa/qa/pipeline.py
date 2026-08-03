"""QA validation run: corpus + hand-authored QA records -> validated JSONL + run artifacts.

Writes:
    qa.jsonl               -- one QARecord per line (the export half of the exit gate)
    qa_record.schema.json  -- the QA JSON Schema for this run
    validation_report.json -- per-record failures ({} when all pass)
    run_manifest.json      -- reproducibility record (commit, config hash+version, counts)
"""

from __future__ import annotations

import json
import logging
import subprocess
from dataclasses import dataclass
from pathlib import Path

from data2qa.qa.config import QAConfig
from data2qa.qa.corpus import load_corpus
from data2qa.qa.export import load_qa_records, write_qa_jsonl
from data2qa.qa.models import QARecord, qa_record_json_schema
from data2qa.qa.validation import validate_records

log = logging.getLogger(__name__)


@dataclass
class QAValidationResult:
    records: list[QARecord]
    report: dict[str, list[str]]
    output_dir: Path
    run_manifest: dict

    @property
    def ok(self) -> bool:
        return not self.report


def run_qa_validation(
    canonical_path: str | Path,
    chunks_path: str | Path,
    qa_path: str | Path,
    config: QAConfig,
    output_dir: str | Path,
) -> QAValidationResult:
    """Validate hand-authored QA records against a corpus and write the run artifacts."""
    corpus = load_corpus(canonical_path, chunks_path)
    records = load_qa_records(qa_path)
    report = validate_records(records, corpus)

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    write_qa_jsonl(out_dir / "qa.jsonl", records)
    _write_json(out_dir / "qa_record.schema.json", qa_record_json_schema())
    _write_json(out_dir / "validation_report.json", report)

    run_manifest = {
        "code_commit": _git_commit(),
        "qa_config_version": config.qa_config_version,
        "qa_schema_version": config.schema_version,
        "config_hash": config.config_hash(),
        "canonical_path": str(canonical_path),
        "chunks_path": str(chunks_path),
        "qa_path": str(qa_path),
        "qa_count": len(records),
        "failed_count": len(report),
        "seed": 0,
        "output_location": str(out_dir),
    }
    _write_json(out_dir / "run_manifest.json", run_manifest)

    log.info("validated %d QA records (%d failed) into %s", len(records), len(report), out_dir)
    return QAValidationResult(records, report, out_dir, run_manifest)


def _write_json(path: Path, payload: dict) -> None:
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _git_commit() -> str:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True
        )
        return result.stdout.strip()
    except (subprocess.CalledProcessError, OSError):
        return "unknown"
