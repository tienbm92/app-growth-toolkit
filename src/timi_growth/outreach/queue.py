"""O3: hàng đợi DM theo expected_value, giới hạn/ngày, gắn benefit còn sức chứa."""
from __future__ import annotations

import argparse
import json
import math
import sys

from . import _io, attribution, config, state, templates

KIND_PREF = {"offer_code": 0, "feature_slot": 1, "shoutout": 2}


def expected_value(lead: dict) -> float:
    return round(lead["score"] / 100 * math.log10((lead.get("followers") or 0) + 10), 3)


def bucket_limit(platform: str, country: str, kids: bool, default: int) -> int:
    """Giới hạn DM/ngày theo (nền tảng, nước[, kids]); không khai báo thì dùng trần chung."""
    key = (platform.lower(), country.upper())
    if kids and (*key, "kids") in config.PLATFORM_DM_LIMITS:
        return min(default, config.PLATFORM_DM_LIMITS[(*key, "kids")])
    return min(default, config.PLATFORM_DM_LIMITS.get(key, default))


def build(root, date: str, limit: int | None = None, ts: str | None = None) -> dict:
    limit = limit or config.DAILY_DM_LIMIT
    ts = ts or f"{date}T00:00:00Z"
    apps = _io.load_apps(root)
    quarter = _io.quarter_of(date)
    bdata = _io.load_benefits(root)
    remaining = {b["benefit_id"]: b["quarterly_capacity"] - b["used_this_quarter"]
                 for b in bdata["benefits"] if b["quarter"] == quarter}
    cands, skipped = [], []
    for lead in _io.list_leads(root):
        if lead["status"] != "new":
            continue
        if _io.no_contact_hit(root, lead["platform"], lead["handle"], lead["lead_id"], date):
            skipped.append({"lead_id": lead["lead_id"], "reason": "no_contact"})
            # lead nằm trong no_contact không được ở trạng thái 'new': đóng để dữ liệu nhất quán
            state.apply(root, lead["lead_id"], "closed", ts, note="đóng tự động: nằm trong no_contact.yml")
            continue
        if _io.contacted_this_quarter(root, lead, date):
            skipped.append({"lead_id": lead["lead_id"], "reason": "đã liên hệ trong quý"}); continue
        cands.append((expected_value(lead), lead))
    cands.sort(key=lambda t: (-t[0], t[1]["lead_id"]))
    items = []
    used_bucket: dict[tuple, int] = {}
    for ev, lead in cands:
        if len(items) >= limit:
            break
        app_id = lead["apps"][0]
        app = apps[app_id]
        kids = "kids" in (app.get("flags") or [])
        bkey = (lead["platform"], lead["country"].upper(), kids)
        if used_bucket.get(bkey, 0) >= bucket_limit(lead["platform"], lead["country"], kids, limit):
            skipped.append({"lead_id": lead["lead_id"], "reason": "vượt giới hạn DM/ngày của nhóm "
                            f"{lead['platform']}-{lead['country']}{'-kids' if kids else ''}"})
            continue
        used_bucket[bkey] = used_bucket.get(bkey, 0) + 1
        opts = sorted((b for b in bdata["benefits"]
                       if b["app_id"] == app_id and b["quarter"] == quarter and remaining.get(b["benefit_id"], 0) > 0),
                      key=lambda b: KIND_PREF.get(b["kind"], 9))
        benefit = opts[0] if opts else None
        if benefit:
            remaining[benefit["benefit_id"]] -= 1   # giữ chỗ trong hàng đợi, chưa trừ used
        link = attribution.ensure(root, lead["lead_id"], app_id, ts=ts)
        lang = templates.lang_for(lead["country"])
        url = link.get("product_page_url") or app.get("store_url", "")
        if benefit:
            draft = templates.render("intro", lang, handle=lead["handle"], app_name=app["name"],
                                     benefit=templates.benefit_label(benefit["kind"], lang, app["name"]),
                                     link=url)
        else:
            draft = templates.render("intro-plain", lang, handle=lead["handle"], app_name=app["name"], link=url)
        items.append({
            "rank": len(items) + 1, "lead_id": lead["lead_id"], "app_id": app_id,
            "profile_url": lead["profile_url"], "handle": lead["handle"], "draft_text": draft,
            "benefit_id": benefit["benefit_id"] if benefit else None, "expected_value": ev,
        })
        state.apply(root, lead["lead_id"], "queued", ts)
    out = {"schema_version": 1, "date": date, "daily_dm_limit": limit, "items": items}
    if items:
        _io.write_yaml(root / "queue" / f"dm_queue_{date}.yml", out)
    out["skipped"] = skipped
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="timi_growth.outreach.queue")
    _io.add_cli_root(ap)
    ap.add_argument("--date", required=True)
    ap.add_argument("--limit", type=int, default=None)
    a = ap.parse_args(argv)
    try:
        res = build(_io.portfolio_root(a.root), a.date, a.limit)
    except (ValueError, FileNotFoundError, KeyError) as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False))
        return 1
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
