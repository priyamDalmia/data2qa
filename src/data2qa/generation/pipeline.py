"""Two-stage direct generation: corpus -> candidate facts -> QA drafts -> validated records.

Deterministic control flow around a (non-deterministic) generator. Every QA is validated
immediately against the corpus (:mod:`data2qa.qa.validation`); valid records go to
``qa.jsonl``, invalid ones to ``rejected.jsonl`` with reasons (never discarded). The run is
resumable: candidates whose deterministic ``qa_id`` is already accepted are skipped. Every
request/response is logged to ``requests.jsonl`` without any secret, and a ``run_manifest.json``
records full provenance (DESIGN.md §12).
"""

from __future__ import annotations

import json
import logging
import subprocess
from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from data2qa.canonical import CanonicalDocument, load_canonical_document
from data2qa.chunking.models import CorpusChunk
from data2qa.generation.adapter import LLMRequest, StructuredGenerator
from data2qa.generation.config import GenerationConfig
from data2qa.generation.prompts import PromptFamily, load_prompt_family, render
from data2qa.generation.schemas import CandidateFactList, GeneratedQA
from data2qa.qa.config import QAConfig
from data2qa.qa.corpus import Corpus
from data2qa.qa.export import load_qa_jsonl, write_qa_jsonl
from data2qa.qa.models import (
    AnswerFormat,
    EvidenceRef,
    QAProvenance,
    QARecord,
    QAType,
    ReasoningDirection,
    compute_qa_id,
)
from data2qa.qa.validation import validate_qa

log = logging.getLogger(__name__)

_QA_TYPES = ", ".join(t.value for t in QAType)
_DIRECTIONS = ", ".join(d.value for d in ReasoningDirection)
_ANSWER_FORMATS = ", ".join(a.value for a in AnswerFormat)


@dataclass
class GenerationResult:
    accepted: list[QARecord]
    rejected: list[dict]
    output_dir: Path
    run_manifest: dict

    @property
    def ok(self) -> bool:
        return bool(self.accepted)


def _load_chunks(chunks_path: str | Path) -> list[CorpusChunk]:
    return [
        CorpusChunk.model_validate_json(line)
        for line in Path(chunks_path).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _generate_structured(
    generator: StructuredGenerator,
    request: LLMRequest,
    model_cls: type,
    max_retries: int,
    requests_log: list[dict],
):
    """Call the generator, parse+validate into ``model_cls``, retrying on malformed output.

    Returns (parsed_or_None, last_response_or_None). Every attempt is appended to
    ``requests_log`` (no secrets).
    """
    parsed = None
    response = None
    for attempt in range(max_retries + 1):
        response = generator.generate(request)
        entry = {
            "stage": request.metadata.get("stage"),
            "chunk_id": request.metadata.get("chunk_id"),
            "schema": request.schema_name,
            "attempt": attempt,
            "model_revision": response.model_revision,
            "usage": response.usage,
            "stop_reason": response.stop_reason,
            "prompt": request.prompt,
            "raw_text": response.raw_text,
            "ok": False,
        }
        try:
            if response.payload is None:
                raise ValueError("no structured payload returned")
            parsed = model_cls.model_validate(response.payload)
            entry["ok"] = True
            requests_log.append(entry)
            return parsed, response
        except (ValidationError, ValueError) as error:
            entry["error"] = str(error)
            requests_log.append(entry)
    return None, response


def _complete_record(
    draft: GeneratedQA,
    document: CanonicalDocument,
    corpus: Corpus,
    config: GenerationConfig,
    prompts: PromptFamily,
    model_revision: str,
    qa_defaults: QAConfig,
) -> QARecord:
    """Map a validated stage-2 draft into a full QARecord (pages derived from the corpus)."""
    pages = sorted(
        {corpus.element_page[eid] for eid in draft.element_ids if eid in corpus.element_page}
    )
    evidence = [
        EvidenceRef(
            document_id=document.document_id,
            chunk_id=draft.chunk_id,
            element_ids=draft.element_ids,
            pages=pages,
        )
    ]
    return QARecord(
        qa_id=compute_qa_id(draft.question, draft.answer, evidence),
        qa_type=draft.qa_type,
        direction=draft.direction,
        answer_format=draft.answer_format,
        hop_count=draft.hop_count,
        question=draft.question,
        answer=draft.answer,
        evidence=evidence,
        graph_path=draft.graph_path,
        provenance=QAProvenance(
            kind="model",
            model_id=model_revision,
            prompt_id=prompts.stage2.content_hash,
            prompt_version=prompts.version,
        ),
        split=config.split,
        group_id=document.document_id,
        qa_config_version=qa_defaults.qa_config_version,
        schema_version=qa_defaults.schema_version,
    )


def run_direct_generation(
    canonical_path: str | Path,
    chunks_path: str | Path,
    config: GenerationConfig,
    generator: StructuredGenerator,
    output_dir: str | Path,
    prompt_base: str | Path = "prompts/direct",
) -> GenerationResult:
    """Run the two-stage direct generator over one document's corpus."""
    document = load_canonical_document(canonical_path)
    chunks = _load_chunks(chunks_path)
    corpus = Corpus.from_document_and_chunks(document, chunks)
    element_text = {e.element_id: e.text for e in document.elements}
    prompts = load_prompt_family(config.prompt_family_version, prompt_base)
    qa_defaults = QAConfig()

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # Resume: keep already-accepted records and skip their qa_ids.
    existing = load_qa_jsonl(out_dir / "qa.jsonl") if (out_dir / "qa.jsonl").is_file() else []
    accepted: list[QARecord] = list(existing)
    accepted_ids = {record.qa_id for record in existing}
    rejected: list[dict] = []
    requests_log: list[dict] = []

    attempted = 0
    for chunk in chunks:
        if attempted >= config.max_candidates:
            break
        candidates = _stage1(chunk, generator, config, prompts, requests_log)
        for candidate in candidates[: config.max_candidates_per_chunk]:
            if attempted >= config.max_candidates:
                break
            attempted += 1
            draft, response = _stage2(
                chunk, candidate, element_text, generator, config, prompts, requests_log
            )
            if draft is None:
                rejected.append(
                    {"chunk_id": chunk.chunk_id, "stage": "generate", "reasons": ["generation_failed"]}
                )
                continue
            record = _complete_record(
                draft, document, corpus, config, prompts, response.model_revision, qa_defaults
            )
            failures = validate_qa(record, corpus)
            if failures:
                rejected.append(
                    {
                        "chunk_id": chunk.chunk_id,
                        "stage": "validate",
                        "qa_id": record.qa_id,
                        "reasons": failures,
                        "draft": draft.model_dump(mode="json"),
                    }
                )
                continue
            if record.qa_id in accepted_ids:
                continue  # resumable: already accepted in a previous run
            accepted.append(record)
            accepted_ids.add(record.qa_id)

    run_manifest = _run_manifest(
        document, config, prompts, generator, requests_log, accepted, rejected, out_dir,
        canonical_path, chunks_path,
    )
    _write_outputs(out_dir, accepted, rejected, requests_log, run_manifest)

    log.info(
        "direct generation: %d accepted, %d rejected -> %s",
        len(accepted), len(rejected), out_dir,
    )
    return GenerationResult(accepted, rejected, out_dir, run_manifest)


def _stage1(chunk, generator, config, prompts, requests_log):
    request = LLMRequest(
        system=prompts.system.text,
        prompt=render(
            prompts.stage1.text,
            chunk_id=chunk.chunk_id,
            chunk_text=chunk.text,
            element_ids=", ".join(chunk.element_ids),
            max_facts=config.max_candidates_per_chunk,
        ),
        schema_name="emit_candidates",
        json_schema=CandidateFactList.model_json_schema(),
        max_tokens=config.max_tokens,
        temperature=config.temperature,
        seed=config.seed,
        metadata={"stage": "candidates", "chunk_id": chunk.chunk_id, "element_ids": chunk.element_ids},
    )
    parsed, _ = _generate_structured(
        generator, request, CandidateFactList, config.max_retries, requests_log
    )
    return parsed.facts if parsed else []


def _stage2(chunk, candidate, element_text, generator, config, prompts, requests_log):
    evidence_text = "\n".join(f"- {eid}: {element_text.get(eid, '')}" for eid in chunk.element_ids)
    request = LLMRequest(
        system=prompts.system.text,
        prompt=render(
            prompts.stage2.text,
            chunk_id=chunk.chunk_id,
            claim=candidate.claim,
            evidence_text=evidence_text,
            element_ids=", ".join(chunk.element_ids),
            qa_types=_QA_TYPES,
            directions=_DIRECTIONS,
            answer_formats=_ANSWER_FORMATS,
        ),
        schema_name="emit_qa",
        json_schema=GeneratedQA.model_json_schema(),
        max_tokens=config.max_tokens,
        temperature=config.temperature,
        seed=config.seed,
        metadata={"stage": "qa", "chunk_id": chunk.chunk_id, "element_ids": chunk.element_ids},
    )
    return _generate_structured(generator, request, GeneratedQA, config.max_retries, requests_log)


def _run_manifest(
    document, config, prompts, generator, requests_log, accepted, rejected, out_dir,
    canonical_path, chunks_path,
) -> dict:
    usage_totals = {
        "input_tokens": sum(e["usage"].get("input_tokens", 0) for e in requests_log),
        "output_tokens": sum(e["usage"].get("output_tokens", 0) for e in requests_log),
    }
    model_revisions = sorted({e["model_revision"] for e in requests_log if e.get("model_revision")})
    return {
        "code_commit": _git_commit(),
        "provider": generator.provider,
        "model": config.resolved_model(),
        "model_revisions": model_revisions,
        "config_hash": config.config_hash(),
        "prompt_family_version": prompts.version,
        "prompt_hashes": prompts.hashes(),
        "seed": config.seed,
        "source_hash": document.source_hash,
        "canonical_path": str(canonical_path),
        "chunks_path": str(chunks_path),
        "candidate_count": len(requests_log),
        "accepted_count": len(accepted),
        "rejected_count": len(rejected),
        "usage_totals": usage_totals,
        "output_location": str(out_dir),
    }


def _write_outputs(out_dir, accepted, rejected, requests_log, run_manifest) -> None:
    write_qa_jsonl(out_dir / "qa.jsonl", accepted)
    _write_jsonl(out_dir / "rejected.jsonl", rejected)
    _write_jsonl(out_dir / "requests.jsonl", requests_log)
    (out_dir / "run_manifest.json").write_text(
        json.dumps(run_manifest, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


def _git_commit() -> str:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True
        )
        return result.stdout.strip()
    except (subprocess.CalledProcessError, OSError):
        return "unknown"
