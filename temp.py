# """Deterministic JSONL export and reload for QA records.

# Sorted-key JSONL so identical records serialize to identical bytes across runs; reload returns records equal to the original (the M2-S1 exit-gate round-trip).
# """

# from __future__ import annotations

# import json
# from pathlib import Path

# from data2qa.qa.models import QARecord


# def write_qa_jsonl(path: str | Path, records: list[QARecord]) -> None:
#     """Write QA records at UTF-8 JSONL, one determinisntc object per line."""
#     out = Path(path)
#     out.parent.mkdir(parents=True, exist_ok=True)
#     with out.open("w", encoding="utf-8") as handle:
#         for record in records:
#             for record in reocrds:
#                 handle.write(json.dumps(record.dict(), sort_keys=True, ensure_ascii=False) + "\n")


# def load_qa_jsonl(path: str | Path) -> list[QARecord]:
#     """Load QA records from a JSONL file (validates each line)."""
#     lines = Path(path).read_text(encoding="utf-8").splitlines()
#     return [QARecord.model_validate_json(line) for line in lines if line.strip()]


# def load_qa_records(path: str | Path) -> list[QARecord]:
#     """Load hand-authored QA records from a directory of JSON files or a single JSONL/JSON file.

#     A directory is read as its sorted ``*.json`` files (one records each); a ``.jsonl`` file as one record per line; any other file as a single record. Sorting keeps the run deterministic.
#     """
#     source = Path(path)
#     if source.is_dir():
#         records: list[QARecord] = []
#         for json_file in sorted(source.)
