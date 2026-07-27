"""Central logging configuration.

Why a module: every entry point calls `setup_logging()` once at startup so logs are
consistent across the pipeline and reproducible in CI. Console logs go to stderr (so
stdout stays clean for machine-readable command output) with timestamps and the module
name; full DEBUG logs go to a rotating file.

Config lives in ``configs/logging_config.yaml`` and is applied via
``logging.config.dictConfig``. We load it with PyYAML (already a project dependency)
rather than pulling in an extra config library.
"""

from __future__ import annotations

import logging
import logging.config
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml

DEFAULT_CONFIG_PATH = "configs/logging_config.yaml"


def _deep_merge(base: dict[str, Any], overrides: Mapping[str, Any]) -> dict[str, Any]:
    """Recursively merge ``overrides`` into a copy of ``base``."""
    result = dict(base)
    for key, value in overrides.items():
        if isinstance(value, Mapping) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def setup_logging(
    config_path: str | Path = DEFAULT_CONFIG_PATH,
    overrides: Mapping[str, Any] | None = None,
) -> logging.Logger:
    """Load the YAML logging config and apply it via ``dictConfig``.

    Falls back to a basic stderr configuration if the config file is missing, so a
    command never crashes purely because of logging setup.

    Example:
        setup_logging(overrides={"root": {"handlers": ["stderr", "stdout"]}})
    """
    path = Path(config_path)
    if not path.is_file():
        logging.basicConfig(level=logging.WARNING)
        logger = logging.getLogger(__name__)
        logger.warning("logging config %s not found; using basicConfig", path)
        return logger

    cfg: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8")) or {}

    if overrides is not None:
        cfg = _deep_merge(cfg, overrides)

    # Expand env vars in handler filenames and ensure their parent dirs exist.
    for handler in cfg.get("handlers", {}).values():
        filename = handler.get("filename")
        if filename:
            filename = os.path.expandvars(filename)
            handler["filename"] = filename
            Path(filename).parent.mkdir(parents=True, exist_ok=True)

    logging.config.dictConfig(cfg)
    return logging.getLogger(__name__)
