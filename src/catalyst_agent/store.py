"""Dated snapshots on disk: data/snapshots/YYYY-MM-DDTHHZ.json.gz"""

from __future__ import annotations

import gzip
from datetime import date, datetime
from pathlib import Path

from .models import Change, Snapshot


def snapshot_path(dirpath: Path, at: datetime) -> Path:
    return dirpath / f"{at.strftime('%Y-%m-%dT%HZ')}.json.gz"


def save(snap: Snapshot, dirpath: Path) -> Path:
    p = snapshot_path(dirpath, snap.generated_at)
    with gzip.open(p, "wt", encoding="utf-8") as f:
        f.write(snap.model_dump_json())
    return p


def list_snapshots(dirpath: Path) -> list[Path]:
    return sorted(dirpath.glob("*.json.gz"))


def load(p: Path) -> Snapshot:
    with gzip.open(p, "rt", encoding="utf-8") as f:
        return Snapshot.model_validate_json(f.read())


def latest(dirpath: Path) -> Snapshot | None:
    snaps = list_snapshots(dirpath)
    return load(snaps[-1]) if snaps else None


def changes_since(dirpath: Path, since: date) -> list[Change]:
    """Changes between consecutive snapshots taken after `since` (the snapshot just before `since` is the base)."""
    from .diff import diff_snapshots

    paths = list_snapshots(dirpath)
    stamps = [datetime.strptime(p.name.split(".")[0], "%Y-%m-%dT%HZ").date() for p in paths]
    start = max([i for i, d in enumerate(stamps) if d < since], default=0)
    out: list[Change] = []
    prev = load(paths[start]) if paths else None
    for p in paths[start + 1:]:
        cur = load(p)
        out += diff_snapshots(prev, cur)
        prev = cur
    return out
