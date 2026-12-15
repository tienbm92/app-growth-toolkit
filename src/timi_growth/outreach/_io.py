"""IO tối thiểu theo CONTRACT (thay bằng registry/store.py của agent 01 khi có)."""
from __future__ import annotations

import json
import os
import re
from datetime import date, datetime, timezone
from pathlib import Path

import yaml

SCHEMA_VERSION = 1


def portfolio_root(root: str | Path | None = None) -> Path:
    if root:
        return Path(root)
    env = os.environ.get("TIMI_PORTFOLIO_DIR")
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[3].parent / "timi-portfolio"


def repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def now_ts() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def today_str() -> str:
    return date.today().isoformat()


def date_of(ts_or_date: str) -> date:
    return date.fromisoformat(ts_or_date[:10])


def quarter_of(ts_or_date: str) -> str:
    d = date_of(ts_or_date)
    return f"{d.year}-Q{(d.month - 1) // 3 + 1}"


def read_yaml(path: Path, default=None):
    if not path.exists():
        return default
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return default if data is None else data


def write_yaml(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        yaml.safe_dump(data, f, sort_keys=False, allow_unicode=True)


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def append_jsonl(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def rewrite_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def make_lead_id(platform: str, handle: str) -> str:
    h = handle.strip().lstrip("@").lower()
    return f"{platform.lower()}-{h}"


# ---- thực thể ----
def lead_path(root: Path, lead_id: str) -> Path:
    return root / "leads" / f"{lead_id}.yml"


def load_lead(root: Path, lead_id: str) -> dict:
    lead = read_yaml(lead_path(root, lead_id))
    if lead is None:
        raise FileNotFoundError(f"không có lead {lead_id}")
    return lead


def save_lead(root: Path, lead: dict) -> None:
    write_yaml(lead_path(root, lead["lead_id"]), lead)


def list_leads(root: Path) -> list[dict]:
    d = root / "leads"
    if not d.exists():
        return []
    return [read_yaml(p) for p in sorted(d.glob("*.yml"))]


def load_apps(root: Path) -> dict[str, dict]:
    data = read_yaml(root / "apps.yml", {"apps": []})
    return {a["app_id"]: a for a in data.get("apps", [])}


def load_benefits(root: Path) -> dict:
    return read_yaml(root / "benefits.yml", {"schema_version": 1, "benefits": []})


def save_benefits(root: Path, data: dict) -> None:
    write_yaml(root / "benefits.yml", data)


def load_no_contact(root: Path) -> dict:
    return read_yaml(root / "no_contact.yml", {"schema_version": 1, "entries": []})


def conv_path(root: Path, lead_id: str) -> Path:
    return root / "conversations" / f"{lead_id}.jsonl"


def activity_path(root: Path, lead_id: str) -> Path:
    return root / "activity" / f"{lead_id}.jsonl"


def has_inbound(root: Path, lead_id: str) -> bool:
    return any(m.get("direction") == "in" for m in read_jsonl(conv_path(root, lead_id)))


def no_contact_hit(root: Path, platform: str, handle: str, lead_id: str, today: str) -> dict | None:
    h = handle.lstrip("@").lower()
    for e in load_no_contact(root).get("entries", []):
        same = e.get("lead_id") == lead_id or (
            str(e.get("platform", "")).lower() == platform.lower()
            and str(e.get("handle", "")).lstrip("@").lower() == h
        )
        if not same:
            continue
        exp = e.get("expires")
        if exp is None or str(exp) >= today:
            return e
    return None


def contacted_this_quarter(root: Path, lead: dict, today: str) -> bool:
    """Quy tắc 1 lần/quý: đã liên hệ trong quý và họ chưa trả lời."""
    lc = lead.get("last_contacted_at")
    if not lc or quarter_of(str(lc)) != quarter_of(today):
        return False
    return not has_inbound(root, lead["lead_id"])


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", s.lower())


def add_cli_root(ap) -> None:
    ap.add_argument("--root", default=None, help="thư mục timi-portfolio")
