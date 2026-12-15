"""A2: báo cáo tuần markdown + đánh giá kill criteria.

`--week D`: D là ngày cuối của tuần báo cáo (tuần = D-6..D). Snapshot hiện tại = mới nhất <= D,
snapshot tuần trước = mới nhất <= D-7.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import timedelta
from pathlib import Path

from .common import latest_snapshot, load_apps, load_yaml, parse_date, portfolio_root
from .kill import evaluate

AGREED_PLUS = {"agreed", "awaiting_post", "posted", "measured"}
SENT_PLUS = {"sent", "replied", "no_reply", "negotiating", "agreed", "awaiting_post",
             "posted", "measured"}
POST_KINDS = {"post", "story", "reply", "repost"}
STATUS_ORDER = ["new", "queued", "sent", "replied", "no_reply", "negotiating", "agreed",
                "awaiting_post", "posted", "measured", "closed", "declined"]


def _jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    return rows


def _pct(num: float, den: float) -> str:
    return f"{num / den * 100:.1f}%" if den else "n/a"


def _delta(cur, prev) -> str:
    if prev is None:
        return "(mới)"
    d = cur - prev
    return f"{'+' if d >= 0 else ''}{d:g}"


def funnel(asc: dict) -> dict:
    return {
        "impressions": asc["impressions"],
        "page_views": asc["page_views"],
        "downloads": asc["first_time_downloads"],
        "paid": asc.get("paid_conversions"),
    }


def outreach_stats(root: Path, app_id: str, snapshot: dict | None, benefits: list[dict]) -> dict:
    leads = []
    for p in sorted((root / "leads").glob("*.yml")) if (root / "leads").is_dir() else []:
        lead = load_yaml(p, {}) or {}
        if app_id in (lead.get("apps") or []):
            leads.append(lead)
    by_status = Counter(l.get("status", "new") for l in leads)
    # "đã gửi" = có tin out thật (không phải nháp) HOẶC trạng thái từ sent trở đi; lead closed/declined vẫn tính
    sent = []
    replied = 0
    posted = 0
    committed = 0
    for l in leads:
        convo = _jsonl(root / "conversations" / f"{l['lead_id']}.jsonl")
        if l.get("status") in SENT_PLUS or any(
                m.get("direction") == "out" and not m.get("draft") for m in convo):
            sent.append(l)
        if any(m.get("direction") == "in" for m in convo):
            replied += 1
        acts = _jsonl(root / "activity" / f"{l['lead_id']}.jsonl")
        has_post = any(a.get("kind") in POST_KINDS for a in acts)
        if has_post:
            posted += 1
        if l.get("status") in AGREED_PLUS or has_post or l.get("commitment"):
            committed += 1
    # lượt tải theo ct
    links = (load_yaml(root / "attribution.yml", {}) or {}).get("links", [])
    ct_of = {k["ct_param"]: k["lead_id"] for k in links if k.get("app_id") == app_id}
    by_ct_raw = ((snapshot or {}).get("asc") or {}).get("downloads_by_ct") or {}
    by_lead = {ct_of[ct]: n for ct, n in by_ct_raw.items() if ct in ct_of}
    ct_total = sum(by_lead.values())
    used = sum(b.get("used_this_quarter", 0) for b in benefits if b.get("app_id") == app_id)
    return {
        "leads_total": len(leads),
        "by_status": {s: by_status[s] for s in STATUS_ORDER if by_status[s]},
        "sent": len(sent),
        "replied": replied,
        "reply_rate": replied / len(sent) if sent else None,
        "committed": committed,
        "posted": posted,
        "post_rate": posted / committed if committed else None,
        "downloads_by_lead": by_lead,
        "downloads_ct_total": ct_total,
        "benefits_used": used,
        "benefit_per_download": used / ct_total if ct_total else None,
    }


def build_report(root: Path, week_end) -> tuple[str, dict]:
    apps = load_apps(root)
    benefits = (load_yaml(root / "benefits.yml", {}) or {}).get("benefits", [])
    prev_day = week_end - timedelta(days=7)
    data: dict = {"week_end": week_end.isoformat(), "apps": {}}
    lines = [f"# Báo cáo tuần {(week_end - timedelta(days=6)).isoformat()} → {week_end.isoformat()}", ""]
    lines.append("Số liệu ASC trễ ~2 ngày; thay đổi = snapshot hiện tại trừ snapshot tuần trước "
                 "(cùng cửa sổ `window_days` thì so sánh được).")
    lines.append("")
    for app in apps:
        aid = app["app_id"]
        cur = latest_snapshot(root, aid, week_end)
        prev = latest_snapshot(root, aid, prev_day)
        if prev and cur and prev[0] == cur[0]:
            prev = None
        snap = cur[1] if cur else None
        lines.append(f"## {app.get('name', aid)} (`{aid}`, {app.get('status', '?')})")
        entry: dict = {"snapshot_date": cur[0].isoformat() if cur else None}
        if not snap:
            lines += ["Chưa có snapshot.", ""]
            data["apps"][aid] = entry
            continue
        asc = snap["asc"]
        f = funnel(asc)
        pf = funnel(prev[1]["asc"]) if prev else {}
        lines.append(f"Snapshot {cur[0]} (cửa sổ {asc['window_days']} ngày, dữ liệu tới {asc['data_through']})"
                     + (f"; so với {prev[0]}" if prev else "; chưa có tuần trước"))
        lines += ["", "| Bước | Số | Đổi | Tỷ lệ từ bước trước |", "|---|---|---|---|"]
        steps = [("Impressions", "impressions", None), ("Page views", "page_views", "impressions"),
                 ("Downloads", "downloads", "page_views"), ("Paid", "paid", "downloads")]
        for label, key, up in steps:
            v = f[key]
            if v is None:
                lines.append(f"| {label} | n/a | | |")
                continue
            pv = pf.get(key)
            rate = _pct(v, f[up]) if up and f[up] is not None else ""
            lines.append(f"| {label} | {v:g} | {_delta(v, pv)} | {rate} |")
        entry["funnel"] = f
        ev = evaluate(app, snap, week_end)
        entry["kill"] = ev
        lines += ["", f"**Kill criteria** ({ev['criteria'] or 'chưa đặt'}): **{ev['verdict'].upper()}**"
                  + (f" tại D+{ev['checkpoint']}" if ev["checkpoint"] else ""), ""]
        lines += [f"- {r}" for r in ev["reasons"]]
        if ev["diagnosis"]:
            m = ev["diagnosis"]["metrics"]
            lines.append(f"- phễu: {m['impressions_per_day']} impressions/ngày; "
                         f"page view→tải {m['pageview_to_download']}; tải→mua {m['download_to_paid']}")
        lines.append(f"- bước kế: {ev['next_step']}")
        o = outreach_stats(root, aid, snap, benefits)
        entry["outreach"] = o
        lines += ["", "**Outreach**: " + (f"{o['leads_total']} lead" if o["leads_total"] else "chưa có lead")]
        if o["leads_total"]:
            lines.append("- theo trạng thái: " + ", ".join(f"{s} {n}" for s, n in o["by_status"].items()))
            lines.append(f"- tỷ lệ trả lời: {_pct(o['replied'], o['sent'])} ({o['replied']}/{o['sent']} lead đã gửi)")
            lines.append(f"- tỷ lệ đăng: {_pct(o['posted'], o['committed'])} ({o['posted']}/{o['committed']} lead đã nhận lời)")
            lines.append(f"- lượt tải theo `ct`: {o['downloads_ct_total']}"
                         + (" (" + ", ".join(f"{k}: {v}" for k, v in o["downloads_by_lead"].items()) + ")"
                            if o["downloads_by_lead"] else ""))
            bpd = o["benefit_per_download"]
            lines.append(f"- lợi ích đã dùng quý này: {o['benefits_used']}; chi phí lợi ích/lượt tải: "
                         + (f"{bpd:.2f}" if bpd is not None else "n/a (chưa có lượt tải theo ct)"))
        lines.append("")
        data["apps"][aid] = entry
    return "\n".join(lines) + "\n", data


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="timi_growth.analytics.report")
    ap.add_argument("--week", required=True, help="ngày cuối tuần YYYY-MM-DD")
    ap.add_argument("--root")
    args = ap.parse_args(argv)
    try:
        root = portfolio_root(args.root)
        week_end = parse_date(args.week)
        md, data = build_report(root, week_end)
        out = root / "reports" / f"week_{week_end.isoformat()}.md"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(md, encoding="utf-8")
    except (OSError, ValueError, KeyError) as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False), file=sys.stderr)
        return 1
    summary = {"report": str(out), "verdicts": {a: v.get("kill", {}).get("verdict") for a, v in data["apps"].items()}}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
