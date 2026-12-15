"""Tiện ích dùng chung cho analytics: gốc portfolio, đọc snapshot/apps."""
from __future__ import annotations

import json
import os
from datetime import date, datetime
from pathlib import Path

import yaml


def portfolio_root(root: str | os.PathLike | None = None) -> Path:
    if root:
        return Path(root)
    env = os.environ.get("TIMI_PORTFOLIO_DIR")
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[3].parent / "timi-portfolio"


def parse_date(value: str | date) -> date:
    if isinstance(value, date):
        return value
    return datetime.strptime(value[:10], "%Y-%m-%d").date()


def load_yaml(path: Path, default=None):
    if not path.exists():
        return default
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return default if data is None else data


def load_apps(root: Path) -> list[dict]:
    data = load_yaml(root / "apps.yml", {}) or {}
    return list(data.get("apps", []))


def list_snapshot_dates(root: Path) -> list[date]:
    base = root / "snapshots"
    if not base.is_dir():
        return []
    out = []
    for p in base.iterdir():
        if p.is_dir():
            try:
                out.append(parse_date(p.name))
            except ValueError:
                continue
    return sorted(out)


def load_snapshot(root: Path, day: date, app_id: str) -> dict | None:
    p = root / "snapshots" / day.isoformat() / f"{app_id}.json"
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def latest_snapshot(root: Path, app_id: str, on_or_before: date) -> tuple[date, dict] | None:
    """Snapshot mới nhất của app có ngày <= on_or_before."""
    for d in reversed(list_snapshot_dates(root)):
        if d <= on_or_before:
            snap = load_snapshot(root, d, app_id)
            if snap is not None:
                return d, snap
    return None
