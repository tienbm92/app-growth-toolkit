"""Helper dùng chung cho các view chỉ-đọc (profile, ledger, recontact): không ghi file."""
from __future__ import annotations

import json
import re
from datetime import date

from . import _io

WINDOW_RANK = {"24h": 1, "3d": 2, "7d": 3}
POST_KINDS = ("post", "story")


def quarter_start(q: str) -> str:
    year, n = q.split("-Q")
    return date(int(year), (int(n) - 1) * 3 + 1, 1).isoformat()


def next_quarter(q: str) -> str:
    year, n = q.split("-Q")
    y, n = int(year), int(n)
    return f"{y + 1}-Q1" if n == 4 else f"{y}-Q{n + 1}"


def metric_view(m: dict) -> dict:
    return {k: m.get(k) for k in ("window", "captured_at", "views", "likes", "comments", "shares")}


def post_view(a: dict) -> dict:
    by_window = {}
    for m in a.get("metrics", []):    # nếu trùng mốc thì lấy số đo chụp muộn nhất
        w = m["window"]
        if w not in by_window or m["captured_at"] >= by_window[w]["captured_at"]:
            by_window[w] = m
    return {"url": a["url"], "kind": a["kind"], "ts": a["ts"], "disclosure_ok": a.get("disclosure_ok"),
            "metrics": {w: metric_view(by_window[w]) for w in sorted(by_window, key=WINDOW_RANK.get)}}


def posts_of(root, lead_id: str) -> list[dict]:
    rows = [a for a in _io.read_jsonl(_io.activity_path(root, lead_id)) if a["kind"] in POST_KINDS]
    return [post_view(a) for a in sorted(rows, key=lambda r: r["ts"])]


def latest_metric(posts: list[dict]) -> dict | None:
    """Số đo mới nhất: bài đăng mới nhất có số đo, mốc cao nhất của bài đó."""
    for p in sorted(posts, key=lambda r: r["ts"], reverse=True):
        if p["metrics"]:
            w = max(p["metrics"], key=WINDOW_RANK.get)
            return {"url": p["url"], **p["metrics"][w]}
    return None


def best_metric(posts: list[dict]) -> dict | None:
    best = None
    for p in posts:
        for m in p["metrics"].values():
            if best is None or (m.get("views") or 0) > (best.get("views") or 0):
                best = {"url": p["url"], **m}
    return best


def downloads_by_ct(root, app_id: str, today: str | None = None) -> dict:
    """downloads_by_ct của snapshot mới nhất (<= today) có trường này; {} nếu không có."""
    d = root / "snapshots"
    if not d.exists():
        return {}
    for day in sorted((p for p in d.iterdir() if p.is_dir() and (not today or p.name <= today)),
                      key=lambda p: p.name, reverse=True):
        f = day / f"{app_id}.json"
        if f.exists():
            asc = (json.loads(f.read_text(encoding="utf-8")).get("asc") or {})
            if asc.get("downloads_by_ct") is not None:
                return asc["downloads_by_ct"]
    return {}


def attribution_links(root) -> list[dict]:
    return (_io.read_yaml(root / "attribution.yml", {"links": []}) or {}).get("links", [])


def link_for(links: list[dict], lead_id: str, app_id: str | None) -> dict | None:
    cands = [l for l in links if l["lead_id"] == lead_id]
    return next((l for l in cands if l["app_id"] == app_id), cands[0] if cands else None)


def cpp_id_of(root, link: dict | None) -> str | None:
    """cpp_id suy từ product_page_url (ppid=<ppid> tra cpp.yml, hoặc cpp=<cpp_id> trực tiếp)."""
    url = (link or {}).get("product_page_url") or ""
    m = re.search(r"[?&]cpp=([^&#]+)", url)
    if m:
        return m.group(1)
    m = re.search(r"[?&]ppid=([^&#]+)", url)
    if m:
        pages = (_io.read_yaml(root / "cpp.yml", {"pages": []}) or {}).get("pages", [])
        return next((p["cpp_id"] for p in pages if p.get("ppid") == m.group(1)), m.group(1))
    return None


def sent_messages(root, lead_id: str) -> list[dict]:
    return [m for m in _io.read_jsonl(_io.conv_path(root, lead_id)) if not m.get("draft")]


def contact_quarters(root, lead: dict) -> list[str]:
    qs = {_io.quarter_of(m["ts"]) for m in sent_messages(root, lead["lead_id"]) if m["direction"] == "out"}
    if lead.get("last_contacted_at"):
        qs.add(_io.quarter_of(str(lead["last_contacted_at"])))
    return sorted(qs)


def last_message(root, lead_id: str) -> dict | None:
    msgs = sent_messages(root, lead_id)
    return max(msgs, key=lambda m: m["ts"]) if msgs else None


def cell(v) -> str:
    return "-" if v in (None, "", [], {}) else str(v).replace("|", "/").replace("\n", " ")


def md_table(headers: list[str], rows: list[list]) -> str:
    if not rows:
        return "_(trống)_\n"
    out = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    out += ["| " + " | ".join(cell(c) for c in r) + " |" for r in rows]
    return "\n".join(out) + "\n"


def emit(res: dict, fmt: str, to_md) -> str:
    return to_md(res) if fmt == "md" else json.dumps(res, ensure_ascii=False, indent=2)


def add_view_args(ap, today_required: bool = False) -> None:
    _io.add_cli_root(ap)
    ap.add_argument("--today", default=None, required=today_required)
    ap.add_argument("--format", choices=("json", "md"), default="json")
