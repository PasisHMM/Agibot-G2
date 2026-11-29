"""Configuration loading: defaults merged with an optional YAML file."""
from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "configs" / "default.yaml"


def _deep_merge(base: dict, extra: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in (extra or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def _load_yaml(path: Path) -> dict:
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


DEFAULTS: dict[str, Any] = _load_yaml(DEFAULT_CONFIG_PATH)


def load_config(path: str | Path | None = None, overrides: dict | None = None) -> dict:
    """Return DEFAULTS merged with the YAML at `path` and then with `overrides`."""
    cfg = copy.deepcopy(DEFAULTS)
    if path:
        cfg = _deep_merge(cfg, _load_yaml(Path(path)))
    if overrides:
        cfg = _deep_merge(cfg, overrides)
    return cfg


def resolve_path(p: str | Path) -> Path:
    """Resolve a relative path against the CWD first, then the project root."""
    p = Path(p)
    if p.is_absolute() or p.exists():
        return p
    return PROJECT_ROOT / p
