"""O6: lead cần hành động — quá hạn đăng, chụp số đo, cảm ơn, follow-up."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import timedelta

from . import _io, config


def scan(root, today: str) -> dict:
    t = _io.date_of(today)
    actions = []

    def add(lead, action, detail, due=None):
        actions.append({"lead_id": lead["lead_id"], "action": action, "detail": detail, "due": due})

    for lead in _io.list_leads(root):
        lid, st = lead["lead_id"], lead["status"]
        if st == "sent" and lead.get("next_check") and str(lead["next_check"]) <= today:
            add(lead, "follow_up", "quá hạn chờ trả lời; nhắc 1 lần hoặc đánh dấu no_reply", str(lead["next_check"]))
        if st == "awaiting_post":
            due = (lead.get("commitment") or {}).get("due_date")
            if due and str(due) < today:
                add(lead, "overdue_post", f"quá hạn đăng ({due}); nhắc nhẹ hoặc đóng", str(due))
        acts = _io.read_jsonl(_io.activity_path(root, lid))
        posts = [a for a in acts if a["kind"] in ("post", "story")]
        for p in posts:
            if not p.get("disclosure_ok"):
                add(lead, "fix_disclosure", f"bài {p['url']} thiếu dòng công khai quảng cáo", p["ts"][:10])
            done = {m["window"] for m in p.get("metrics", [])}
            for w, days in config.METRIC_WINDOWS.items():
                due_day = _io.date_of(p["ts"]) + timedelta(days=days)
                if w not in done and t >= due_day:
                    add(lead, f"capture_{w}", f"chụp số đo {w} cho {p['url']}", due_day.isoformat())
        if posts and st in ("posted", "measured"):
            first = min(p["ts"] for p in posts)
            thanked = any(m["direction"] == "out" and m.get("label") == "thanks" and m["ts"] >= first
                          for m in _io.read_jsonl(_io.conv_path(root, lid)) if not m.get("draft"))
            if not thanked:
                add(lead, "thank", "chưa cảm ơn sau bài đăng", first[:10])
    return {"today": today, "count": len(actions), "actions": actions}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="timi_growth.outreach.monitor")
    _io.add_cli_root(ap)
    ap.add_argument("--today", required=True)
    a = ap.parse_args(argv)
    try:
        res = scan(_io.portfolio_root(a.root), a.today)
    except (ValueError, FileNotFoundError) as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False))
        return 1
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
