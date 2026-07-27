"""Source registry: register local manuals by content hash with rights metadata.

Upstream of the canonical representation (DESIGN.md section 5):

    manual file + explicit metadata -> SHA-256 -> stable document_id -> manifest

We never copy manual bytes into version control and never store raw local paths in
the manifest -- only the basename, content hash, size, and declared metadata. Rights
fields are explicit enums that always permit ``unknown``, so provenance is recorded
rather than guessed. Registration only hashes bytes; it does not parse or convert the
document (that is a later milestone).
"""

from __future__ import annotations

import json
import logging
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, field_validator

from data2qa.ids import document_id, sha256_file, sha256_text

log = logging.getLogger(__name__)

MANIFEST_SCHEMA_VERSION = "1"

# Extensions accepted for registration.
ALLOWED_EXTENSIONS = {".pdf"}

_MEDIA_TYPES = {".pdf": "application/pdf"}

# Volatile fields excluded from the deterministic manifest hash so that metadata
# timestamps never change the identity of unchanged source bytes + declared metadata.
_VOLATILE_FIELDS = ("registered_at",)


class SourceAccess(StrEnum):
    PUBLIC = "public"
    PRIVATE = "private"
    LICENSED = "licensed"
    UNKNOWN = "unknown"


class RedistributionStatus(StrEnum):
    PERMITTED = "permitted"
    PROHIBITED = "prohibited"
    RESTRICTED = "restricted"
    UNKNOWN = "unknown"


class DerivedTextPublicationStatus(StrEnum):
    PERMITTED = "permitted"
    PROHIBITED = "prohibited"
    RESTRICTED = "restricted"
    UNKNOWN = "unknown"


class SourceDocument(BaseModel):
    """A registered source file: content-derived identity plus declared metadata."""

    model_config = ConfigDict(extra="forbid")

    # Computed from the file bytes.
    document_id: str
    source_filename: str
    source_hash: str
    media_type: str
    file_size_bytes: int

    # Declared descriptive metadata (free-form for now).
    product_family: str | None = None
    product_model: str | None = None
    manufacturer: str | None = None
    document_type: str | None = None
    document_version: str | None = None
    publication_date: str | None = None
    language: str | None = None

    # Explicit rights metadata: default to `unknown`, never guessed automatically.
    licence_name: str | None = None
    source_access: SourceAccess = SourceAccess.UNKNOWN
    redistribution_status: RedistributionStatus = RedistributionStatus.UNKNOWN
    derived_text_publication_status: DerivedTextPublicationStatus = (
        DerivedTextPublicationStatus.UNKNOWN
    )
    source_uri: str | None = None
    registered_at: str | None = None

    @field_validator("source_hash")
    @classmethod
    def _valid_sha256(cls, value: str) -> str:
        if len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
            raise ValueError("source_hash must be a lowercase hex SHA-256 digest")
        return value

    @field_validator("file_size_bytes")
    @classmethod
    def _non_negative(cls, value: int) -> int:
        if value < 0:
            raise ValueError("file_size_bytes must be >= 0")
        return value


class SourceManifest(BaseModel):
    """An ordered collection of registered sources."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = MANIFEST_SCHEMA_VERSION
    sources: list[SourceDocument] = []

    def sorted_sources(self) -> list[SourceDocument]:
        """Sources in stable order (by document id) for deterministic output."""
        return sorted(self.sources, key=lambda source: source.document_id)


def _media_type_for(path: Path) -> str:
    return _MEDIA_TYPES.get(path.suffix.lower(), "application/octet-stream")


def build_source_document(
    source_path: str | Path, metadata: dict | None = None
) -> SourceDocument:
    """Hash a local file and build a validated ``SourceDocument``.

    Computed identity fields take precedence over ``metadata`` so metadata edits can
    never change the identity of unchanged bytes. Only the basename is stored.
    """
    path = Path(source_path)
    if not path.is_file():
        raise FileNotFoundError(f"source file not found: {path}")
    if path.suffix.lower() not in ALLOWED_EXTENSIONS:
        raise ValueError(
            f"unsupported extension {path.suffix!r}; allowed: {sorted(ALLOWED_EXTENSIONS)}"
        )

    source_hash = sha256_file(path)
    record = {
        **(metadata or {}),
        "document_id": document_id(source_hash),
        "source_filename": path.name,
        "source_hash": source_hash,
        "media_type": _media_type_for(path),
        "file_size_bytes": path.stat().st_size,
    }
    return SourceDocument.model_validate(record)


def upsert_source(manifest: SourceManifest, record: SourceDocument) -> SourceManifest:
    """Return a manifest with ``record`` inserted or replaced by matching document id."""
    kept = [s for s in manifest.sources if s.document_id != record.document_id]
    kept.append(record)
    return SourceManifest(schema_version=manifest.schema_version, sources=kept)


def _canonical_payload(manifest: SourceManifest) -> dict:
    sources = []
    for source in manifest.sorted_sources():
        record = source.model_dump(mode="json")
        for field in _VOLATILE_FIELDS:
            record.pop(field, None)
        sources.append(record)
    return {"schema_version": manifest.schema_version, "sources": sources}


def manifest_content_hash(manifest: SourceManifest) -> str:
    """Deterministic SHA-256 over the manifest's stable content (excludes volatile fields)."""
    blob = json.dumps(
        _canonical_payload(manifest),
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return sha256_text(blob)


def save_manifest(manifest: SourceManifest, path: str | Path) -> None:
    """Write the manifest deterministically (stable ordering, sorted keys, trailing newline)."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": manifest.schema_version,
        "sources": [s.model_dump(mode="json") for s in manifest.sorted_sources()],
    }
    out.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def load_manifest(path: str | Path) -> SourceManifest:
    """Load and validate a source manifest from JSON."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return SourceManifest.model_validate(data)


def register_source(
    source_path: str | Path,
    metadata_path: str | Path | None,
    manifest_path: str | Path,
) -> SourceDocument:
    """Register a source into a manifest, creating or updating it in place (idempotent)."""
    metadata = None
    if metadata_path is not None:
        metadata = json.loads(Path(metadata_path).read_text(encoding="utf-8"))

    record = build_source_document(source_path, metadata)

    manifest_p = Path(manifest_path)
    manifest = load_manifest(manifest_p) if manifest_p.is_file() else SourceManifest()
    manifest = upsert_source(manifest, record)
    save_manifest(manifest, manifest_p)

    log.info(
        "registered %s as %s in %s",
        record.source_filename,
        record.document_id,
        manifest_p,
    )
    return record
