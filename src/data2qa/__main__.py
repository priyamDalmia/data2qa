import sys
import argparse

from pydantic import ValidationError

from data2qa.canonical import load_canonical_document


def _validate_fixture(path: str) -> int:
    try:
        document = load_canonical_document(path)
    except (ValidationError, ValueError, OSError) as e:
        print(f"Error validating {path}: {e}")
        return 1

    page_count = document.page_count
    print(f"Document ID: {document.document_id}")
    print(f"Element count: {len(document.elements)}")
    print(f"Page count: {page_count}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="data2qa")
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate = subparsers.add_parser(
        "validate-fixture",
        help="Validate a canonical document JSON and print a deterministic summary of its contents.",
    )
    validate.add_argument("path", help="Path to the canonical document JSON file.")

    args = parser.parse_args()

    if args.command == "validate-fixture":
        return _validate_fixture(args.path)

    parser.error(f"Unknown command. {args.command} is not a valid command.")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
