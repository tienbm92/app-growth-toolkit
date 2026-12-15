"""Validator: schema + quy tắc chéo. CLI: python -m timi_growth.registry.validate [--root DIR]"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

from jsonschema import Draft202012Validator

from .store import StoreError, load_schema, portfolio_root, read_jsonl, read_yaml

_SCHEMAS: dict[str, Draft202012Validator] = {}


def _validator(name: str) -> Draft202012Validator:
    if name not in _SCHEMAS:
        _SCHEMAS[name] = Draft202012Validator(load_schema(name))
    return _SCHEMAS[name]


def _quarter(ts_or_date: str) -> str:
    y, m = int(ts_or_date[:4]), int(ts_or_date[5:7])
    return f"{y}-Q{(m - 1) // 3 + 1}"


def _schema_errors(name: str, data, where: str) -> list[str]:
    errs = []
    for e in sorted(_validator(name).iter_errors(data), key=lambda e: list(map(str, e.path))):
        loc = "/".join(map(str, e.path)) or "<root>"
        errs.append(f"{where}: [schema] {loc}: {e.message}")
    return errs


def _load(path: Path, errs: list[str], root: Path):
    rel = path.relative_to(root)
    try:
        return read_yaml(path)
    except StoreError as e:
        errs.append(f"{rel}: [parse] {e}")
        return None


def _load_jsonl(path: Path, schema: str, errs: list[str], root: Path) -> list[dict]:
    rel = path.relative_to(root)
    try:
        rows = read_jsonl(path)
    except StoreError as e:
        errs.append(f"{rel}: [parse] {e}")
        return []
    for i, r in enumerate(rows, 1):
        errs.extend(_schema_errors(schema, r, f"{rel}:{i}"))
    return rows


def validate(root: Path) -> list[str]:
    root = Path(root)
    errs: list[str] = []
    if not root.is_dir():
        return [f"{root}: [root] thư mục không tồn tại"]

    def single(fname: str, schema: str):
        p = root / fname
        if not p.exists():
            errs.append(f"{fname}: [missing] thiếu file bắt buộc")
            return None
        d = _load(p, errs, root)
        if d is None:
            if not any(e.startswith(f"{fname}: [parse]") for e in errs):
                errs.append(f"{fname}: [schema] file rỗng")
            return None
        n = len(errs)
        errs.extend(_schema_errors(schema, d, fname))
        return d if len(errs) == n else d  # vẫn dùng cho quy tắc chéo nếu cấu trúc đủ dùng

    apps = single("apps.yml", "apps")
    auds = single("audiences.yml", "audiences")
    bens = single("benefits.yml", "benefits")
    nc = single("no_contact.yml", "no_contact")

    def items(d, key):
        return [x for x in (d.get(key) or []) if isinstance(x, dict)] if isinstance(d, dict) else []

    app_list, aud_list, ben_list, nc_list = items(apps, "apps"), items(auds, "audiences"), items(bens, "benefits"), items(nc, "entries")

    def dup(vals, label, where):
        seen = set()
        for v in vals:
            if v in seen:
                errs.append(f"{where}: [duplicate] {label} trùng: {v}")
            seen.add(v)

    dup([a.get("app_id") for a in app_list], "app_id", "apps.yml")
    dup([a.get("tag") for a in aud_list], "audience tag", "audiences.yml")
    dup([b.get("benefit_id") for b in ben_list], "benefit_id", "benefits.yml")
    app_ids = {a.get("app_id") for a in app_list}
    tags = {a.get("tag") for a in aud_list}
    benefits = {b.get("benefit_id"): b for b in ben_list}

    for a in app_list:
        for t in a.get("audiences") or []:
            if t not in tags:
                errs.append(f"apps.yml: [ref] app {a.get('app_id')} dùng audience không tồn tại: {t}")
    for b in ben_list:
        if b.get("app_id") not in app_ids:
            errs.append(f"benefits.yml: [ref] benefit {b.get('benefit_id')} trỏ app_id không tồn tại: {b.get('app_id')}")
        cap, used = b.get("quarterly_capacity"), b.get("used_this_quarter")
        if isinstance(cap, int) and isinstance(used, int) and used > cap:
            errs.append(f"benefits.yml: [capacity] benefit {b.get('benefit_id')} dùng {used} vượt sức chứa {cap}")

    nc_ids = set()
    for e in nc_list:
        nc_ids.add(e.get("lead_id"))
    dup([e.get("lead_id") for e in nc_list], "lead_id", "no_contact.yml")

    # --- leads ---
    leads: dict[str, dict] = {}
    persons: list[tuple[str, dict]] = []
    lead_dir = root / "leads"
    for p in sorted(lead_dir.glob("*.yml")) if lead_dir.is_dir() else []:
        rel = p.relative_to(root)
        d = _load(p, errs, root)
        if d is None:
            continue
        errs.extend(_schema_errors("lead", d, str(rel)))
        if not isinstance(d, dict):
            continue
        lid = d.get("lead_id")
        if lid != p.stem:
            errs.append(f"{rel}: [duplicate] lead_id '{lid}' không khớp tên file '{p.stem}'")
        if lid in leads:
            errs.append(f"{rel}: [duplicate] lead_id trùng: {lid}")
        leads[lid] = d
        persons.append((p.stem, d))
    # trùng người thật (platform+handle) dưới lead_id khác nhau
    by_person = defaultdict(list)
    for stem, d in persons:
        by_person[(d.get("platform"), str(d.get("handle", "")).lower())].append(stem)
    for (pf, h), ids in by_person.items():
        if len(ids) > 1:
            errs.append(f"leads: [duplicate] cùng người {pf}/{h} ở nhiều lead_id: {sorted(ids)}")

    for lid, d in leads.items():
        rel = f"leads/{lid}.yml"
        for a in d.get("apps") or []:
            if a not in app_ids:
                errs.append(f"{rel}: [ref] app_id không tồn tại: {a}")
        for t in d.get("audience_tags") or []:
            if t not in tags:
                errs.append(f"{rel}: [ref] audience tag không tồn tại: {t}")
        c = d.get("commitment")
        if isinstance(c, dict):
            if c.get("app_id") and c["app_id"] not in app_ids:
                errs.append(f"{rel}: [ref] commitment.app_id không tồn tại: {c['app_id']}")
            if c.get("benefit_id") and c["benefit_id"] not in benefits:
                errs.append(f"{rel}: [ref] commitment.benefit_id không tồn tại: {c['benefit_id']}")
        if lid in nc_ids and d.get("status") not in ("declined", "closed", "no_reply"):
            errs.append(f"{rel}: [no_contact] lead nằm trong no_contact.yml nhưng status={d.get('status')}")

    # benefit vượt sức chứa theo cam kết của lead
    commit_count: dict[str, int] = defaultdict(int)
    for d in leads.values():
        c = d.get("commitment")
        if isinstance(c, dict) and c.get("benefit_id") and d.get("status") not in ("declined", "closed", "no_reply"):
            commit_count[c["benefit_id"]] += 1
    for bid, n in commit_count.items():
        b = benefits.get(bid)
        if b and isinstance(b.get("quarterly_capacity"), int) and n > b["quarterly_capacity"]:
            errs.append(f"benefits.yml: [capacity] benefit {bid} có {n} lead cam kết, vượt sức chứa {b['quarterly_capacity']}")

    # --- conversations / activity ---
    conv_dir = root / "conversations"
    for p in sorted(conv_dir.glob("*.jsonl")) if conv_dir.is_dir() else []:
        rows = _load_jsonl(p, "conversation_line", errs, root)
        rel = p.relative_to(root)
        if p.stem not in leads:
            errs.append(f"{rel}: [ref] không có lead tương ứng: {p.stem}")
        for r in rows:
            if r.get("app_id") and r["app_id"] not in app_ids:
                errs.append(f"{rel}: [ref] app_id không tồn tại: {r['app_id']}")
        # một người chỉ được liên hệ 1 lần/quý, trừ khi họ đã trả lời trước đó
        replied = False
        first_in_quarter: dict[str, str] = {}
        for r in sorted((x for x in rows if isinstance(x.get("ts"), str)), key=lambda x: x["ts"]):
            if r.get("direction") == "in":
                replied = True
            elif r.get("direction") == "out" and not r.get("draft") and r.get("label", "intro") == "intro":
                q = _quarter(r["ts"])
                if q in first_in_quarter and not replied:
                    errs.append(f"{rel}: [quarter] liên hệ {p.stem} lần 2 trong {q} khi chưa được trả lời (lần 1 {first_in_quarter[q]}, lần 2 {r['ts']})")
                first_in_quarter.setdefault(q, r["ts"])
    act_dir = root / "activity"
    for p in sorted(act_dir.glob("*.jsonl")) if act_dir.is_dir() else []:
        _load_jsonl(p, "activity_line", errs, root)
        if p.stem not in leads:
            errs.append(f"{p.relative_to(root)}: [ref] không có lead tương ứng: {p.stem}")

    # --- attribution ---
    ap = root / "attribution.yml"
    if ap.exists():
        d = _load(ap, errs, root)
        if d is not None:
            errs.extend(_schema_errors("attribution", d, "attribution.yml"))
            seen_ct = set()
            for l in items(d, "links"):
                if l.get("lead_id") not in leads:
                    errs.append(f"attribution.yml: [ref] lead_id không tồn tại: {l.get('lead_id')}")
                if l.get("app_id") not in app_ids:
                    errs.append(f"attribution.yml: [ref] app_id không tồn tại: {l.get('app_id')}")
                if l.get("ct_param") in seen_ct:
                    errs.append(f"attribution.yml: [duplicate] ct_param trùng: {l.get('ct_param')}")
                seen_ct.add(l.get("ct_param"))

    # --- queue ---
    qdir = root / "queue"
    for p in sorted(qdir.glob("dm_queue_*.yml")) if qdir.is_dir() else []:
        rel = p.relative_to(root)
        d = _load(p, errs, root)
        if d is None:
            continue
        errs.extend(_schema_errors("queue", d, str(rel)))
        its = items(d, "items")
        limit = d.get("daily_dm_limit", 20) if isinstance(d, dict) else 20
        if isinstance(limit, int) and len(its) > limit:
            errs.append(f"{rel}: [limit] {len(its)} mục vượt daily_dm_limit {limit}")
        for it in its:
            if it.get("lead_id") not in leads:
                errs.append(f"{rel}: [ref] lead_id không tồn tại: {it.get('lead_id')}")
            elif it.get("lead_id") in nc_ids and leads[it["lead_id"]].get("status") in ("new", "queued"):
                # hàng đợi cũ vẫn giữ lead đã gửi rồi từ chối (no_contact hợp lệ); chỉ lỗi nếu chưa liên hệ
                errs.append(f"{rel}: [no_contact] lead {it.get('lead_id')} nằm trong no_contact.yml")
            if it.get("app_id") not in app_ids:
                errs.append(f"{rel}: [ref] app_id không tồn tại: {it.get('app_id')}")
            if it.get("benefit_id") and it["benefit_id"] not in benefits:
                errs.append(f"{rel}: [ref] benefit_id không tồn tại: {it['benefit_id']}")

    # --- offer_codes / cpp / promo feed (Store Growth) ---
    def optional(fname: str, schema: str, check):
        p = root / fname
        if not p.exists():
            return
        d = _load(p, errs, root) if fname.endswith(".yml") else json.loads(p.read_text(encoding="utf-8"))
        if d is None:
            return
        errs.extend(_schema_errors(schema, d, fname))
        check(d)

    def chk_offers(d):
        for o in items(d, "offers"):
            if o.get("app_id") not in app_ids:
                errs.append(f"offer_codes.yml: [ref] app_id không tồn tại: {o.get('app_id')}")

    def chk_cpp(d):
        dup([c.get("cpp_id") for c in items(d, "pages")], "cpp_id", "cpp.yml")
        for c in items(d, "pages"):
            if c.get("app_id") not in app_ids:
                errs.append(f"cpp.yml: [ref] app_id không tồn tại: {c.get('app_id')}")
            if c.get("audience_tag") and c["audience_tag"] not in tags:
                errs.append(f"cpp.yml: [ref] audience_tag không tồn tại: {c['audience_tag']}")
            if c.get("status") == "live" and not (c.get("ppid") and c.get("url") and c["ppid"] in c["url"]):
                errs.append(f"cpp.yml: [cpp] {c.get('cpp_id')} live phải có ppid và url chứa ppid")

    def chk_feed(d):
        by_app = {a.get("app_id"): a for a in app_list}
        for c in items(d, "cards"):
            app = by_app.get(c.get("app_id"))
            if app is None:
                errs.append(f"feed/promo_feed.json: [ref] app_id không tồn tại: {c.get('app_id')}")
            elif not str(c.get("cta_url", "")).startswith(str(app.get("store_url", "\0"))) or "ct=" not in c.get("cta_url", ""):
                errs.append(f"feed/promo_feed.json: [feed] cta_url của {c.get('id')} phải là store_url của {c.get('app_id')} kèm ct=")
            for t in c.get("audience_tags") or []:
                if t not in tags:
                    errs.append(f"feed/promo_feed.json: [ref] audience tag không tồn tại: {t}")

    optional("offer_codes.yml", "offer_codes", chk_offers)
    optional("cpp.yml", "cpp", chk_cpp)
    optional("feed/promo_feed.json", "feed", chk_feed)

    # --- snapshots ---
    sdir = root / "snapshots"
    for p in sorted(sdir.glob("*/*.json")) if sdir.is_dir() else []:
        rel = p.relative_to(root)
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            errs.append(f"{rel}: [parse] JSON lỗi: {e}")
            continue
        errs.extend(_schema_errors("snapshot", d, str(rel)))
        if isinstance(d, dict) and d.get("app_id") not in app_ids:
            errs.append(f"{rel}: [ref] app_id không tồn tại: {d.get('app_id')}")
        if isinstance(d, dict) and d.get("app_id") != p.stem:
            errs.append(f"{rel}: [ref] app_id '{d.get('app_id')}' không khớp tên file")
    return errs


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="timi_growth.registry.validate")
    ap.add_argument("--root", help="thư mục timi-portfolio (mặc định $TIMI_PORTFOLIO_DIR hoặc ../timi-portfolio)")
    args = ap.parse_args(argv)
    root = portfolio_root(args.root)
    errs = validate(root)
    print(json.dumps({"root": str(root), "ok": not errs, "error_count": len(errs), "errors": errs}, ensure_ascii=False, indent=2))
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
