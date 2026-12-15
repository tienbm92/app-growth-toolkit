"""O1: lead thô -> lọc, chấm điểm, khử trùng lặp -> leads/."""
from __future__ import annotations

import argparse
import json
import sys

import re

from . import _io, config

_PARENT = re.compile(r"\b(mom|mum|dad|mother|father|parent|parents|mama|papa|teacher|educator|pediatric|"
                     r"bố|mẹ|ba mẹ|phụ huynh|giáo viên|親|ママ|パパ|保護者|先生|엄마|아빠|학부모|선생)", re.I)
_MINOR_WORDS = re.compile(
    r"(high school(er)?( student)?|middle school(er)?|elementary|\bteen(ager)?s?\b|\btween\b|\bschoolboy|\bschoolgirl|"
    r"\b\d{1,2}(st|nd|rd|th) grade|\bgrade \d{1,2}\b|kid account|child account|小学生|中学生|초등학생|중학생|"
    r"học sinh|lớp \d{1,2}\b)", re.I)
_SELF_AGE = re.compile(r"(?:\bi['’]?m|\bi am|\bage[: ]|\bmình|\btôi|\bem)\s*(\d{1,2})\b(?!\s*(?:k|%|\+|[a-z]*\s*followers))"
                       r"|\b(\d{1,2})\s*(?:y/?o|yrs? old|years?[- ]old|tuổi|歳|세)\b", re.I)


def minor_signal(raw: dict) -> str | None:
    """Dấu hiệu tài khoản trẻ em/vị thành niên. Dùng cho app cờ `kids` (không nhắm trẻ em)."""
    if raw.get("is_minor") or raw.get("targets_children") or raw.get("audience_kids"):
        return "cờ is_minor/targets_children trong dữ liệu thô"
    bio = raw.get("bio") or ""
    m = _MINOR_WORDS.search(bio)
    if m and not _PARENT.search(bio):
        return f"bio có dấu hiệu học sinh/vị thành niên ({m.group(0)})"
    if not _PARENT.search(bio):
        for m in _SELF_AGE.finditer(bio):
            age = int(m.group(1) or m.group(2))
            if 3 <= age <= config.MINOR_MAX_AGE:
                return f"bio ghi tuổi {age}"
    return None


def _posts(raw: dict) -> list[dict]:
    out = []
    for p in raw.get("recent_posts") or []:
        out.append({"text": p} if isinstance(p, str) else p)
    return out


def score_lead(raw: dict, app: dict, today: str) -> tuple[int, list[str]]:
    score, reasons = 0, []
    kws = app.get("seed_keywords") or []
    posts = " ".join(p.get("text", "") for p in _posts(raw)).lower()
    bio = (raw.get("bio") or "").lower()
    hit_posts = [k for k in kws if k.lower() in posts]
    hit_bio = [k for k in kws if k.lower() in bio and k not in hit_posts]
    for k in hit_posts[:3]:
        score += 12
        reasons.append(f"post gần đây về {k}")
    for k in hit_bio[:2]:
        score += 8
        reasons.append(f"bio chứa {k}")
    overlap = set(raw.get("audience_tags") or []) & set(app.get("audiences") or [])
    if overlap:
        score += 15
        reasons.append("audience khớp: " + ", ".join(sorted(overlap)))
    f = raw.get("followers") or 0
    if 1000 <= f < 10000:
        score += 25; reasons.append("followers 1k-10k")
    elif 500 <= f < 1000:
        score += 10; reasons.append("followers 500-1k")
    elif 10000 <= f < 50000:
        score += 15; reasons.append("followers 10k-50k")
    elif f >= 50000:
        score += 5; reasons.append("followers >=50k (khó đạt, ít phản hồi)")
    stamps = [p["ts"] for p in _posts(raw) if p.get("ts")]
    if stamps:
        days = (_io.date_of(today) - _io.date_of(max(stamps))).days
        if 0 <= days <= 14:
            score += 10
            reasons.append("hoạt động trong 14 ngày")
    return min(score, 100), reasons


def ingest(root, app_id: str, raw_data, today: str | None = None, ts: str | None = None) -> dict:
    today = today or _io.today_str()
    ts = ts or _io.now_ts()
    apps = _io.load_apps(root)
    if app_id not in apps:
        raise ValueError(f"app_id không tồn tại: {app_id}")
    app = apps[app_id]
    items = raw_data.get("leads", []) if isinstance(raw_data, dict) else raw_data
    accepted, rejected, seen = [], [], set()
    for raw in items:
        platform = (raw.get("platform") or "").lower()
        handle = (raw.get("handle") or "").strip().lstrip("@")
        if platform not in config.PLATFORMS or not handle:
            rejected.append({"lead_id": None, "reason": "thiếu/sai platform hoặc handle"})
            continue
        lid = _io.make_lead_id(platform, handle)

        def rej(reason):
            rejected.append({"lead_id": lid, "reason": reason})

        if lid in seen:
            rej("trùng trong file thô"); continue
        seen.add(lid)
        if _io.no_contact_hit(root, platform, handle, lid, today):
            rej("no_contact"); continue
        if "kids" in (app.get("flags") or []):
            sig = minor_signal(raw)
            if sig:
                rej(f"kids: không nhắm trẻ em/vị thành niên ({sig})"); continue
        f = raw.get("followers")
        if f is None or f < config.MIN_FOLLOWERS or f > config.MAX_FOLLOWERS:
            rej(f"followers ngoài khoảng {config.MIN_FOLLOWERS}-{config.MAX_FOLLOWERS}"); continue
        country = (raw.get("country") or "").upper()
        if country not in [c.upper() for c in app.get("countries", [])]:
            rej(f"nước {country or '?'} không thuộc app"); continue
        lang = raw.get("language")
        if lang and lang not in app.get("languages", []):
            rej(f"ngôn ngữ {lang} không thuộc app"); continue
        existing = _io.read_yaml(_io.lead_path(root, lid))
        if existing:
            if app_id in existing.get("apps", []):
                rej("đã có trong portfolio (cùng app)"); continue
            if _io.contacted_this_quarter(root, existing, today):
                rej("đã liên hệ trong quý, chưa trả lời (1 lần/quý)"); continue
            existing["apps"].append(app_id)
            _io.save_lead(root, existing)
            accepted.append({"lead_id": lid, "score": existing["score"], "note": "thêm app vào lead có sẵn"})
            continue
        score, reasons = score_lead(raw, app, today)
        if score < config.MIN_SCORE:
            rej(f"điểm {score} < {config.MIN_SCORE}"); continue
        tags = sorted(set(raw.get("audience_tags") or []) & set(app.get("audiences") or [])) \
            or list(app.get("audiences") or [])[:1]
        lead = {
            "schema_version": 1, "lead_id": lid, "platform": platform, "handle": handle,
            "profile_url": raw.get("profile_url") or f"https://{platform}.com/{handle}",
            "country": country, "audience_tags": tags, "followers": f,
            "score": score, "score_reasons": reasons, "apps": [app_id],
            "status": "new", "status_updated_at": ts, "last_contacted_at": None, "next_check": None,
            "commitment": None, "attribution": None, "disclosure_required": True, "notes": "",
        }
        _io.save_lead(root, lead)
        accepted.append({"lead_id": lid, "score": score})
    return {"app_id": app_id, "accepted": accepted, "rejected": rejected}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="timi_growth.outreach.ingest")
    _io.add_cli_root(ap)
    ap.add_argument("--app", required=True)
    ap.add_argument("--raw", required=True)
    ap.add_argument("--today", default=None)
    a = ap.parse_args(argv)
    try:
        with open(a.raw, encoding="utf-8") as f:
            raw = json.load(f)
        res = ingest(_io.portfolio_root(a.root), a.app, raw, a.today)
    except (ValueError, OSError, json.JSONDecodeError) as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False))
        return 1
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
