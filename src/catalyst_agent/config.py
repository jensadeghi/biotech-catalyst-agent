"""Loads config.yaml, watchlist.yaml and sponsors.yaml from the project root."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from .models import Company

ROOT = Path(os.environ.get("CATALYST_AGENT_ROOT", Path(__file__).resolve().parents[2]))


@lru_cache(maxsize=1)
def load_config() -> dict[str, Any]:
    with open(ROOT / "config.yaml") as f:
        return yaml.safe_load(f)


def load_watchlist(path: Path | None = None) -> list[Company]:
    with open(path or ROOT / "watchlist.yaml") as f:
        data = yaml.safe_load(f)
    return [Company(**c) for c in data["companies"]]


def load_sponsors(path: Path | None = None) -> dict[str, list[str]]:
    """ticker -> exact ClinicalTrials.gov lead-sponsor names, reviewed once (see `catalyst-agent bootstrap`)."""
    p = path or ROOT / "sponsors.yaml"
    if not p.exists():
        return {}
    with open(p) as f:
        data = yaml.safe_load(f) or {}
    return {t: list(v.get("accepted", [])) for t, v in (data.get("sponsors") or {}).items()}


def path(key: str) -> Path:
    p = ROOT / load_config()["paths"][key]
    p.mkdir(parents=True, exist_ok=True)
    return p
