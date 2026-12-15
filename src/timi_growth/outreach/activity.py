"""O6: ghi bài đăng/hoạt động + số đo; disclosure_ok bắt buộc."""
from __future__ import annotations

import argparse
import json
import sys

from . import _io, state

KINDS = {"post", "story", "reply", "repost", "comment", "mention"}
WINDOWS = {"24h", "3d", "7d"}
DETECTED = {"lead_link", "chrome_read", "search"}
SOURCES = {"lead_screenshot", "chrome_read"}


def add_activity(root, lead_id: str, kind: str, platform: str, url: str, detected_by: str,
                 disclosure_ok: bool | None, evidence_path: str | None = None, ts: str | None = None) -> dict:
    ts = ts or _io.now_ts()
    if kind not in KINDS:
        raise ValueError(f"kind không hợp lệ: {kind}")
    if detected_by not in DETECTED:
        raise ValueError(f"detected_by không hợp lệ: {detected_by}")
    if disclosure_ok is None:
        raise ValueError("disclosure_ok bắt buộc (true/false) — phải kiểm bài đăng có dòng công khai quảng cáo")
    lead = _io.load_lead(root, lead_id)
    row = {"schema_version": 1, "ts": ts, "kind": kind, "platform": platform, "url": url,
           "detected_by": detected_by, "disclosure_ok": disclosure_ok,
           "evidence_path": evidence_path, "metrics": []}
    _io.append_jsonl(_io.activity_path(root, lead_id), row)
    if kind in ("post", "story") and lead["status"] == "awaiting_post":
        state.apply(root, lead_id, "posted", ts)
    return row


def add_metric(root, lead_id: str, url: str, window: str, views: int = 0, likes: int = 0,
               comments: int = 0, shares: int = 0, source: str = "lead_screenshot",
               captured_at: str | None = None) -> dict:
    captured_at = captured_at or _io.now_ts()
    if window not in WINDOWS:
        raise ValueError(f"window không hợp lệ: {window}")
    if source not in SOURCES:
        raise ValueError(f"source không hợp lệ: {source}")
    path = _io.activity_path(root, lead_id)
    rows = _io.read_jsonl(path)
    row = next((r for r in rows if r["url"] == url), None)
    if row is None:
        raise ValueError(f"chưa có hoạt động với url {url}; ghi bài đăng trước")
    if any(m["window"] == window for m in row["metrics"]):
        raise ValueError(f"đã có số đo {window} cho {url}")
    row["metrics"].append({"captured_at": captured_at, "window": window, "views": views, "likes": likes,
                           "comments": comments, "shares": shares, "source": source})
    _io.rewrite_jsonl(path, rows)
    lead = _io.load_lead(root, lead_id)
    if window == "7d" and lead["status"] == "posted":
        state.apply(root, lead_id, "measured", captured_at)
    return row


def _bool(v):
    return {"true": True, "false": False}[v.lower()]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="timi_growth.outreach.activity")
    _io.add_cli_root(ap)
    ap.add_argument("--lead", required=True)
    ap.add_argument("--url", required=True)
    ap.add_argument("--kind", default="post")
    ap.add_argument("--platform", default=None)
    ap.add_argument("--detected-by", default="lead_link")
    ap.add_argument("--disclosure-ok", type=_bool, default=None, help="true|false")
    ap.add_argument("--evidence-path", default=None)
    ap.add_argument("--ts", default=None)
    ap.add_argument("--window", default=None, help="24h|3d|7d: thêm số đo cho url đã ghi")
    ap.add_argument("--views", type=int, default=0)
    ap.add_argument("--likes", type=int, default=0)
    ap.add_argument("--comments", type=int, default=0)
    ap.add_argument("--shares", type=int, default=0)
    ap.add_argument("--source", default="lead_screenshot")
    a = ap.parse_args(argv)
    root = _io.portfolio_root(a.root)
    try:
        if a.window:
            res = add_metric(root, a.lead, a.url, a.window, a.views, a.likes, a.comments, a.shares,
                             a.source, a.ts)
        else:
            plat = a.platform or _io.load_lead(root, a.lead)["platform"]
            res = add_activity(root, a.lead, a.kind, plat, a.url, a.detected_by, a.disclosure_ok,
                               a.evidence_path, a.ts)
    except (ValueError, FileNotFoundError) as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False))
        return 1
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
