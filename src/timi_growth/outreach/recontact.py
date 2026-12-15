"""Danh sách đủ điều kiện liên hệ lại ở quý hiện tại (chỉ đọc, không đổi dữ liệu)."""
from __future__ import annotations

import argparse
import json
import sys

from . import _io, _view

# thứ tự nhóm = ưu tiên; mỗi người vào đúng 1 nhóm
GROUPS = [
    ("posted_well", "đã đăng tốt -> nhờ đăng tiếp / tặng benefit mới"),
    ("measured_closed", "measured/closed tốt -> cảm ơn + đề nghị hợp tác tiếp"),
    ("no_reply", "no_reply -> thử lại 1 lần"),
]


def _classify(lead: dict, posts: list[dict], replied: bool) -> str | None:
    st = lead["status"]
    good = bool(posts) and any(p["disclosure_ok"] for p in posts)
    if st == "posted" and good:
        return "posted_well"
    if st in ("measured", "closed") and good:
        return "measured_closed"
    if st == "no_reply" or (st == "sent" and not replied):   # gửi quý trước, im lặng
        return "no_reply"
    return None


def build(root, today: str, app: str | None = None) -> dict:
    q = _io.quarter_of(today)
    groups = {g: [] for g, _ in GROUPS}
    skipped = []
    for lead in _io.list_leads(root):
        if app and app not in (lead.get("apps") or []):
            continue
        lid = lead["lead_id"]
        quarters = _view.contact_quarters(root, lead)
        if not quarters:
            continue          # chưa từng liên hệ: việc của ingest/queue
        past = [x for x in quarters if x < q]
        if not past or q in quarters:
            skipped.append({"lead_id": lid, "reason": f"đã liên hệ trong {q} (1 lần/quý)" if q in quarters
                            else "chưa liên hệ quý trước"})
            continue
        if _io.no_contact_hit(root, lead["platform"], lead["handle"], lid, today):
            skipped.append({"lead_id": lid, "reason": "no_contact còn hiệu lực"})
            continue
        group = _classify(lead, _view.posts_of(root, lid), _io.has_inbound(root, lid))
        if group is None:
            skipped.append({"lead_id": lid, "reason": f"status {lead['status']} không thuộc nhóm liên hệ lại"})
            continue
        posts = _view.posts_of(root, lid)
        best = _view.best_metric(posts)
        last = _view.last_message(root, lid)
        groups[group].append({
            "lead_id": lid, "handle": lead["handle"], "platform": lead["platform"], "apps": lead.get("apps"),
            "status": lead["status"], "score": lead.get("score", 0), "last_contact_quarter": past[-1],
            "best_metric": best, "last_message_ts": last["ts"] if last else None,
            "last_message_label": last.get("label") if last else None,
            "_rank": (best or {}).get("views") or 0,
        })
    out = []
    for g, why in GROUPS:
        items = sorted(groups[g], key=lambda x: (-x["_rank"], -(x["score"] or 0), x["lead_id"]))
        for i, it in enumerate(items, 1):
            it.pop("_rank")
            it["rank"] = i
        out.append({"group": g, "reason": why, "count": len(items), "leads": items})
    return {"today": today, "quarter": q, "app": app, "count": sum(g["count"] for g in out),
            "groups": out, "skipped": skipped}


def to_md(r: dict) -> str:
    out = [f"# Liên hệ lại quý {r['quarter']} ({r['today']}) — {r['count']} người", ""]
    for g in r["groups"]:
        out += [f"## {g['group']} ({g['count']}) — {g['reason']}", _view.md_table(
            ["#", "lead", "status", "score", "số đo tốt nhất", "lần cuối", "nhãn cuối", "quý liên hệ cuối"],
            [[x["rank"], x["lead_id"], x["status"], x["score"],
              (f"{x['best_metric']['window']}: {x['best_metric']['views']}v" if x["best_metric"] else None),
              x["last_message_ts"], x["last_message_label"], x["last_contact_quarter"]] for x in g["leads"]])]
    out += ["## Bỏ qua"] + [f"- {s['lead_id']}: {s['reason']}" for s in r["skipped"]] if r["skipped"] else []
    return "\n".join(out) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="timi_growth.outreach.recontact")
    _view.add_view_args(ap, today_required=True)
    ap.add_argument("--app", default=None)
    a = ap.parse_args(argv)
    try:
        res = build(_io.portfolio_root(a.root), a.today, a.app)
    except (ValueError, FileNotFoundError) as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False))
        return 1
    print(_view.emit(res, a.format, to_md))
    return 0


if __name__ == "__main__":
    sys.exit(main())
