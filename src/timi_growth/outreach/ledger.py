"""Sổ cái lợi ích (chỉ đọc): chương trình nào áp cho ai + tổng theo benefit + cảnh báo."""
from __future__ import annotations

import argparse
import json
import sys

from . import _io, _view


def build(root, today: str | None = None, app: str | None = None, benefit: str | None = None,
          quarter: str | None = None) -> dict:
    today = today or _io.today_str()
    benefits = {b["benefit_id"]: b for b in _io.load_benefits(root)["benefits"]}
    links = _view.attribution_links(root)
    rows, dl_cache = [], {}
    for lead in _io.list_leads(root):
        c = lead.get("commitment")
        if not c:
            continue
        app_id = c.get("app_id") or (lead.get("apps") or [None])[0]
        bid = c.get("benefit_id")
        ben = benefits.get(bid) if bid else None
        if app and app_id != app:
            continue
        if benefit and bid != benefit:
            continue
        row_q = ben["quarter"] if ben else (_io.quarter_of(str(c["due_date"])) if c.get("due_date") else None)
        if quarter and row_q != quarter:
            continue
        link = _view.link_for(links, lead["lead_id"], app_id)
        posts = _view.posts_of(root, lead["lead_id"])
        if app_id not in dl_cache:
            dl_cache[app_id] = _view.downloads_by_ct(root, app_id, today)
        ct = (link or {}).get("ct_param") or (lead.get("attribution") or {}).get("ct_param")
        rows.append({
            "lead_id": lead["lead_id"], "handle": lead["handle"], "app_id": app_id,
            "benefit_id": bid, "benefit_kind": ben["kind"] if ben else None, "quarter": row_q,
            "offer_code": (link or {}).get("offer_code") or (lead.get("attribution") or {}).get("offer_code"),
            "cpp_id": _view.cpp_id_of(root, link), "ct_param": ct, "status": lead["status"],
            "due_date": str(c["due_date"]) if c.get("due_date") else None,
            "posted": bool(posts), "latest_metric": _view.latest_metric(posts),
            "downloads_by_ct": dl_cache[app_id].get(ct) if ct and dl_cache[app_id] else None,
        })
    warnings = []
    for r in rows:
        if r["benefit_id"] and r["benefit_id"] not in benefits:
            warnings.append({"type": "unknown_benefit", "lead_id": r["lead_id"], "benefit_id": r["benefit_id"],
                             "detail": "benefit_id không có trong benefits.yml"})
        if not r["ct_param"]:
            warnings.append({"type": "missing_attribution", "lead_id": r["lead_id"], "benefit_id": r["benefit_id"],
                             "detail": "có commitment nhưng thiếu attribution (ct_param)"})
        if r["benefit_kind"] == "offer_code" and not r["offer_code"]:
            warnings.append({"type": "missing_offer_code", "lead_id": r["lead_id"], "benefit_id": r["benefit_id"],
                             "detail": "benefit offer_code nhưng chưa gắn mã"})
    totals = []
    for bid, b in benefits.items():
        if app and b["app_id"] != app or benefit and bid != benefit or quarter and b["quarter"] != quarter:
            continue
        holders = [r["lead_id"] for r in rows if r["benefit_id"] == bid]
        cap, used = b["quarterly_capacity"], b["used_this_quarter"]
        totals.append({"benefit_id": bid, "app_id": b["app_id"], "kind": b["kind"], "quarter": b["quarter"],
                       "capacity": cap, "used": used, "remaining": cap - used, "holders": holders})
        if used > cap or len(holders) > cap:
            warnings.append({"type": "over_capacity", "benefit_id": bid, "lead_id": None,
                             "detail": f"vượt sức chứa: used {used}, giữ chỗ {len(holders)}, capacity {cap}"})
        elif len(holders) > used and not (app or quarter or benefit):
            warnings.append({"type": "used_mismatch", "benefit_id": bid, "lead_id": None,
                             "detail": f"{len(holders)} lead giữ chỗ nhưng used_this_quarter = {used}"})
    return {"today": today, "filters": {"app": app, "benefit": benefit, "quarter": quarter},
            "rows": rows, "totals": totals, "warnings": warnings}


def to_md(r: dict) -> str:
    out = [f"# Sổ cái lợi ích ({r['today']})", "", "## Theo lead",
           _view.md_table(["lead", "app", "benefit", "kind", "offer_code", "cpp", "ct", "status", "hạn", "đã đăng",
                           "số đo", "tải"],
                          [[x["lead_id"], x["app_id"], x["benefit_id"], x["benefit_kind"], x["offer_code"],
                            x["cpp_id"], x["ct_param"], x["status"], x["due_date"], x["posted"],
                            (f"{x['latest_metric']['window']}: {x['latest_metric']['views']}v"
                             if x["latest_metric"] else None), x["downloads_by_ct"]] for x in r["rows"]]),
           "## Theo benefit",
           _view.md_table(["benefit", "app", "kind", "quý", "capacity", "used", "còn", "đang giữ chỗ"],
                          [[t["benefit_id"], t["app_id"], t["kind"], t["quarter"], t["capacity"], t["used"],
                            t["remaining"], ", ".join(t["holders"])] for t in r["totals"]]),
           "## Cảnh báo"]
    out += [f"- **{w['type']}** {_view.cell(w.get('benefit_id'))} {_view.cell(w.get('lead_id'))}: {w['detail']}"
            for w in r["warnings"]] or ["- (không)"]
    return "\n".join(out) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="timi_growth.outreach.ledger")
    _view.add_view_args(ap)
    ap.add_argument("--app", default=None)
    ap.add_argument("--benefit", default=None)
    ap.add_argument("--quarter", default=None, help="vd 2026-Q4")
    a = ap.parse_args(argv)
    try:
        res = build(_io.portfolio_root(a.root), a.today, a.app, a.benefit, a.quarter)
    except (ValueError, FileNotFoundError) as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False))
        return 1
    print(_view.emit(res, a.format, to_md))
    return 0


if __name__ == "__main__":
    sys.exit(main())
