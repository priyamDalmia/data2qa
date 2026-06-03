"""Central logging configuration.

Why a module: every stage calls `setup_logging()` once at startup so logs are
consistent across the pipeline and reproducible in CI. We log to stderr (so
stdout stays clean for any piped data) with timestamps and the stage name.
"""

from __future__ import annotations

import logging
import sys


def setup_logging(level: str = "INFO") -> logging.Logger:
    """Configure root logging and return the package logger.

    Args:
        level: logging level name, e.g. "INFO" or "DEBUG".
    """
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
        stream=sys.stderr,
        force=True,  # idempotent across repeated calls (e.g. in tests)
    )
    return logging.getLogger("agentic_bench")
