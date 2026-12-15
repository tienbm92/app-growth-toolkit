"""Store Growth: feed promo chéo cho TimiKit (CONTRACT §4).

Nguồn tay: `promo_cards.yml` (id, app_id, title, body, audience_tags, locales). Lệnh này sinh
`feed/promo_feed.json` đúng schema: `cta_url` = store_url của app đích + `?ct=xpromo`; chỉ nhận app `live`;
tag audience phải tồn tại. Tự tin chỉ đọc; không gọi mạng.
CLI: python -m timi_growth.store_growth.feed [--root DIR] [--check]
"""
from __future__ import annotations

import argparse
import json
import sys

from ..registry.store import load_schema, portfolio_root, read_yaml
from jsonschema import Draft202012Validator

CT = "xpromo"


def build(root) -> tuple[dict, list[str]]:
    errs: list[str] = []
    cards_src = root / "promo_cards.yml"
    if not cards_src.exists():
        return {"schema_version": 1, "cards": []}, []
    data = read_yaml(cards_src) or {}
    for e in Draft202012Validator(load_schema("promo_cards")).iter_errors(data):
        errs.append(f"promo_cards.yml: {'/'.join(map(str, e.path))}: {e.message}")
    if errs:
        return {"schema_version": 1, "cards": []}, errs
    apps = {a["app_id"]: a for a in (read_yaml(root / "apps.yml") or {}).get("apps", [])}
    tags = {a["tag"] for a in (read_yaml(root / "audiences.yml") or {}).get("audiences", [])}
    out, seen = [], set()
    for c in data.get("cards", []):
        app = apps.get(c["app_id"])
        if c["id"] in seen:
            errs.append(f"card {c['id']}: id trùng")
        seen.add(c["id"])
        if app is None:
            errs.append(f"card {c['id']}: app_id không tồn tại: {c['app_id']}"); continue
        if app.get("status") != "live":
            errs.append(f"card {c['id']}: app {c['app_id']} chưa live, không đưa vào feed"); continue
        if not app.get("store_url"):
            errs.append(f"card {c['id']}: app {c['app_id']} thiếu store_url"); continue
        bad = [t for t in c.get("audience_tags", []) if t not in tags]
        if bad:
            errs.append(f"card {c['id']}: audience tag không tồn tại: {bad}"); continue
        out.append({"id": c["id"], "app_id": c["app_id"], "title": c["title"], "body": c["body"],
                    "cta_url": f"{app['store_url']}?ct={CT}", "audience_tags": c.get("audience_tags", []),
                    "locales": c.get("locales", [])})
    return {"schema_version": 1, "cards": out}, errs


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="timi_growth.store_growth.feed")
    ap.add_argument("--root")
    ap.add_argument("--check", action="store_true", help="chỉ kiểm, không ghi file")
    a = ap.parse_args(argv)
    root = portfolio_root(a.root)
    feed, errs = build(root)
    if errs:
        print(json.dumps({"ok": False, "errors": errs}, ensure_ascii=False, indent=2))
        return 1
    if not a.check:
        out = root / "feed" / "promo_feed.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(feed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "cards": len(feed["cards"]), "written": not a.check}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
