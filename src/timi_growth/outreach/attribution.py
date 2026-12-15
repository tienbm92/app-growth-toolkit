"""O4: ct_param riêng mỗi lead/app + chỗ gắn Offer Code."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys

from . import _io


def _short(lead_id: str) -> str:
    return _io.slug(lead_id.split("-", 1)[-1])[:20] or "lead"


def ensure(root, lead_id: str, app_id: str, offer_code: str | None = None, ts: str | None = None,
           cpp_id: str | None = None) -> dict:
    """Idempotent: trả link hiện có hoặc tạo mới; cập nhật lead.attribution."""
    ts = ts or _io.now_ts()
    apps = _io.load_apps(root)
    if app_id not in apps:
        raise ValueError(f"app_id không tồn tại: {app_id}")
    lead = _io.load_lead(root, lead_id)
    path = root / "attribution.yml"
    data = _io.read_yaml(path, {"schema_version": 1, "links": []})
    links = data["links"]
    link = next((l for l in links if l["lead_id"] == lead_id and l["app_id"] == app_id), None)
    if link is None:
        base = f"ld-{_short(lead_id)}-{app_id}"
        ct = base
        used = {l["ct_param"] for l in links}
        if ct in used:
            ct = f"ld-{_short(lead_id)}{hashlib.sha1(lead_id.encode()).hexdigest()[:4]}-{app_id}"
        store = apps[app_id].get("store_url")
        link = {
            "lead_id": lead_id, "app_id": app_id, "ct_param": ct, "offer_code": None,
            "product_page_url": f"{store}?ct={ct}" if store else None, "created_at": ts,
        }
        links.append(link)
    if cpp_id:
        page = next((c for c in (_io.read_yaml(root / "cpp.yml", {"pages": []}) or {}).get("pages", [])
                     if c["cpp_id"] == cpp_id), None)
        if page is None or page["app_id"] != app_id:
            raise ValueError(f"cpp {cpp_id} không tồn tại hoặc không thuộc app {app_id}")
        if page["status"] != "live" or not page.get("ppid"):
            raise ValueError(f"cpp {cpp_id} chưa live/thiếu ppid: owner tạo trong ASC rồi cập nhật cpp.yml")
        store = apps[app_id].get("store_url")
        link["product_page_url"] = f"{store}?ppid={page['ppid']}&ct={link['ct_param']}" if store else None
    if offer_code:
        for l in links:
            if l.get("offer_code") == offer_code and (l["lead_id"], l["app_id"]) != (lead_id, app_id):
                raise ValueError(f"offer code {offer_code} đã gắn cho lead khác")
        link["offer_code"] = offer_code
    _io.write_yaml(path, data)
    lead["attribution"] = {"ct_param": link["ct_param"], "offer_code": link.get("offer_code")}
    _io.save_lead(root, lead)
    return link


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="timi_growth.outreach.attribution")
    _io.add_cli_root(ap)
    ap.add_argument("--lead", required=True)
    ap.add_argument("--app", required=True)
    ap.add_argument("--offer-code", default=None)
    ap.add_argument("--cpp", default=None, help="cpp_id (cpp.yml) để gắn ppid vào product_page_url")
    a = ap.parse_args(argv)
    try:
        link = ensure(_io.portfolio_root(a.root), a.lead, a.app, a.offer_code, cpp_id=a.cpp)
    except (ValueError, FileNotFoundError) as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False))
        return 1
    print(json.dumps(link, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
