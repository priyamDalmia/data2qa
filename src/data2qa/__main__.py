"""data2qa command-line interface."""

from __future__ import annotations

import argparse
import json
import sys

from pydantic import ValidationError

from data2qa.canonical import load_canonical_document
from data2qa.source_registry import (
    load_manifest,
    manifest_content_hash,
    register_source,
)
from data2qa.utils import setup_logging

_LOAD_ERRORS = (ValidationError, ValueError, OSError, json.JSONDecodeError)


def _validate_fixture(path: str) -> int:
    try:
        document = load_canonical_document(path)
    except _LOAD_ERRORS as error:
        print(f"Error validating {path}: {error}", file=sys.stderr)
        return 1

    print(f"Document ID: {document.document_id}")
    print(f"Element count: {len(document.elements)}")
    print(f"Page count: {document.page_count}")
    return 0


def _register_source(path: str, metadata: str | None, manifest: str) -> int:
    try:
        record = register_source(path, metadata, manifest)
    except (FileNotFoundError, *_LOAD_ERRORS) as error:
        print(f"Error registering {path}: {error}", file=sys.stderr)
        return 1

    print(f"Registered document ID: {record.document_id}")
    print(f"Manifest: {manifest}")
    return 0


def _validate_manifest(path: str) -> int:
    try:
        manifest = load_manifest(path)
    except _LOAD_ERRORS as error:
        print(f"Error validating {path}: {error}", file=sys.stderr)
        return 1

    print(f"Schema version: {manifest.schema_version}")
    print(f"Source count: {len(manifest.sources)}")
    print(f"Manifest hash: {manifest_content_hash(manifest)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    setup_logging()

    parser = argparse.ArgumentParser(prog="data2qa")
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate = subparsers.add_parser(
        "validate-fixture",
        help="Validate a canonical document JSON and print a summary of its contents.",
    )
    validate.add_argument("path", help="Path to the canonical document JSON file.")

    register = subparsers.add_parser(
        "register-source",
        help="Hash a local source file and register it into a source manifest.",
    )
    register.add_argument("path", help="Path to the local source file to register.")
    register.add_argument(
        "--metadata", help="Path to a JSON file of declared source metadata."
    )
    register.add_argument(
        "--manifest", required=True, help="Path to the source manifest to create or update."
    )

    validate_manifest = subparsers.add_parser(
        "validate-manifest",
        help="Validate a source manifest and print its source count and content hash.",
    )
    validate_manifest.add_argument("path", help="Path to the source manifest JSON file.")

    args = parser.parse_args(argv)

    if args.command == "validate-fixture":
        return _validate_fixture(args.path)
    if args.command == "register-source":
        return _register_source(args.path, args.metadata, args.manifest)
    if args.command == "validate-manifest":
        return _validate_manifest(args.path)

    parser.error(f"Unknown command. {args.command} is not a valid command.")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
