"""Store Growth: kiểm mức sẵn sàng tăng trưởng từng app, chỉ dựa trên dữ liệu portfolio (không đụng repo app).

Mỗi app một danh sách mục: seed_keywords, kill_criteria đo được, launch_date, snapshot gần nhất,
Custom Product Page live, lợi ích còn sức chứa, audience, feed promo. Thiếu mục nào ghi `gap`.
CLI: python -m timi_growth.store_growth.audit [--root DIR] [--app A]
"""
from __future__ import annotations

import argparse
import json
import sys

from ..analytics.common import latest_snapshot, parse_date
from ..analytics.kill import parse_criteria
from ..registry.store import portfolio_root, read_yaml


def audit(root, today: str) -> dict:
    apps = (read_yaml(root / "apps.yml") or {}).get("apps", [])
    benefits = (read_yaml(root / "benefits.yml") or {}).get("benefits", [])
    cpps = (read_yaml(root / "cpp.yml") or {}).get("pages", []) if (root / "cpp.yml").exists() else []
    feed = []
    if (root / "feed" / "promo_feed.json").exists():
        feed = json.loads((root / "feed" / "promo_feed.json").read_text(encoding="utf-8")).get("cards", [])
    offers = (read_yaml(root / "offer_codes.yml") or {}).get("offers", []) if (root / "offer_codes.yml").exists() else []
    day = parse_date(today)
    out = {}
    for a in apps:
        aid = a["app_id"]
        items = {}
        items["seed_keywords"] = bool(a.get("seed_keywords"))
        crit = parse_criteria(a.get("kill_criteria"), a)
        items["kill_criteria_measurable"] = bool(crit["parsed"])
        items["launch_date"] = bool(a.get("launch_date"))
        items["snapshot"] = latest_snapshot(root, aid, day) is not None
        items["cpp_live"] = any(c["app_id"] == aid and c["status"] == "live" for c in cpps)
        items["benefit_capacity"] = any(
            b["app_id"] == aid and b["used_this_quarter"] < b["quarterly_capacity"] for b in benefits)
        items["offer_code_batch"] = any(o["app_id"] == aid and o.get("batches") for o in offers) \
            or not any(b["app_id"] == aid and b["kind"] == "offer_code" for b in benefits)
        # app cờ kids không dùng feed promo (không quảng cáo/liên kết ngoài trong app trẻ em)
        items["promo_feed_card"] = "kids" in (a.get("flags") or []) or any(c["app_id"] == aid for c in feed)
        out[aid] = {"items": items, "gaps": [k for k, v in items.items() if not v]}
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="timi_growth.store_growth.audit")
    ap.add_argument("--root")
    ap.add_argument("--app")
    ap.add_argument("--today", default=None)
    a = ap.parse_args(argv)
    from datetime import date
    res = audit(portfolio_root(a.root), a.today or date.today().isoformat())
    if a.app:
        if a.app not in res:
            print(json.dumps({"error": f"app_id không tồn tại: {a.app}"}, ensure_ascii=False))
            return 1
        res = {a.app: res[a.app]}
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
