"""O5: ngữ cảnh soạn trả lời + kiểm nháp + lưu nháp (draft:true)."""
from __future__ import annotations

import argparse
import json
import re
import sys

from . import _io, templates

DISCLOSURE = re.compile(r"(#PR|#ad\b|#sponsored|#광고|광고|협찬|広告|PR表記|ステマ|プロモーション|sponsored|disclos|paid partnership|提供)", re.I)
KIND_PATTERNS = {
    "offer_code": re.compile(r"(offer ?code|promo ?code|redeem|オファーコード|プロモコード|コード|코드)", re.I),
    "feature_slot": re.compile(r"(feature slot|featured|掲載枠|紹介枠|특집|노출 ?권)", re.I),
    "shoutout": re.compile(r"(shout-?out|シャウトアウト|ショウトアウト)", re.I),
}
COUNT = re.compile(r"(\d+)\s*(?:x\s*)?(?:offer ?codes?|promo ?codes?|codes?|コード|個|개|코드)", re.I)


KIDS_TARGETING = re.compile(
    r"((hey|hi|hello|dear|yo)[ ,]+(kids|children|kiddos|little ones|boys|girls|teens)\b"
    r"|\b(kids|children|teens|students)[,!:]?\s+(download|get|try|use|install|click|tap|grab|set)\b"
    r"|\b(download|get|try|install)\b[^.!?]{0,40}\byourself\b"
    r"|\b(for|to)\s+(you\s+)?(kids|children)\s+to\s+(download|use|install)\b"
    r"|\bdon'?t (tell|ask) (your )?(mom|dad|parents)\b)", re.I)
KIDS_DATA = re.compile(
    r"(your (child|kid|son|daughter)['’]?s?\s+(name|age|birthday|photo|picture|school|address)"
    r"|(send|share|tell)[^.!?]{0,30}(photo|picture|name|age)[^.!?]{0,20}(of )?(your )?(child|kid|son|daughter))", re.I)


def _kids_apps(root, lead: dict) -> list[str]:
    apps = _io.load_apps(root)
    return [a for a in lead.get("apps", []) if "kids" in (apps.get(a, {}).get("flags") or [])]


def _benefits_for(root, lead: dict, today: str) -> list[dict]:
    q = _io.quarter_of(today)
    return [b for b in _io.load_benefits(root)["benefits"]
            if b["app_id"] in lead.get("apps", []) and b["quarter"] == q]


def _promised(root, lead: dict) -> list[dict]:
    """Lợi ích đã hứa: commitment + benefit gắn trong hàng đợi đã xếp cho lead."""
    out = []
    c = lead.get("commitment")
    if c and c.get("benefit_id"):
        out.append({"source": "commitment", "benefit_id": c["benefit_id"], "due_date": c.get("due_date")})
    qdir = root / "queue"
    if qdir.exists():
        for p in sorted(qdir.glob("dm_queue_*.yml")):
            for it in (_io.read_yaml(p, {}) or {}).get("items", []):
                if it["lead_id"] == lead["lead_id"] and it.get("benefit_id"):
                    out.append({"source": f"queue:{p.stem[-10:]}", "benefit_id": it["benefit_id"]})
    return out


def context(root, lead_id: str, today: str | None = None) -> dict:
    today = today or _io.today_str()
    lead = _io.load_lead(root, lead_id)
    bens = _benefits_for(root, lead, today)
    return {
        "lead": lead,
        "promised": _promised(root, lead),
        "benefits_available": [
            {**b, "remaining": b["quarterly_capacity"] - b["used_this_quarter"]} for b in bens],
        "history": _io.read_jsonl(_io.conv_path(root, lead_id)),
        "rules": ["Chỉ soạn nháp; owner duyệt và gửi",
                  "Không hứa vượt sức chứa hoặc trái lời hứa cũ",
                  "Khi nói tới lợi ích phải có dòng công khai quảng cáo (#PR/広告/광고)",
                  "Kiểm: python -m timi_growth.outreach.reply --lead L --check-draft 'nội dung'"],
    }


def check_draft(root, lead_id: str, text: str, benefit_id: str | None = None,
                today: str | None = None) -> dict:
    today = today or _io.today_str()
    lead = _io.load_lead(root, lead_id)
    bens = _benefits_for(root, lead, today)
    held = (lead.get("commitment") or {}).get("benefit_id")
    # chưa có commitment: lời hứa cũ là benefit đã gắn trong hàng đợi DM (chưa giữ chỗ, chỉ để kiểm mâu thuẫn)
    queued = None if held else next(
        (p["benefit_id"] for p in _promised(root, lead) if p["source"].startswith("queue:")), None)
    violations = []
    if _kids_apps(root, lead):
        if KIDS_TARGETING.search(text):
            violations.append("app cờ kids: nháp nói với trẻ em/vị thành niên; chỉ được nói với phụ huynh/giáo viên")
        if KIDS_DATA.search(text):
            violations.append("app cờ kids: không xin/ghi dữ liệu trẻ em (tên, tuổi, ảnh, trường)")
    mentioned_kinds = {k for k, rx in KIND_PATTERNS.items() if rx.search(text)}
    if benefit_id:
        b = next((x for x in _io.load_benefits(root)["benefits"] if x["benefit_id"] == benefit_id), None)
        if b is None:
            violations.append(f"benefit {benefit_id} không tồn tại")
        else:
            mentioned_kinds.add(b["kind"])
            if held and held != benefit_id:
                violations.append(f"trái lời hứa cũ: lead đã được hứa {held}, nháp nói {benefit_id}")
            elif queued and queued != benefit_id:
                violations.append(f"trái lời hứa cũ: DM đầu đã hứa {queued} (hàng đợi), nháp nói {benefit_id}")
            elif not held and b["used_this_quarter"] >= b["quarterly_capacity"]:
                violations.append(f"vượt sức chứa: {benefit_id} đã dùng hết quý")
    for kind in sorted(mentioned_kinds):
        pool = [b for b in bens if b["kind"] == kind]
        if held and any(b["benefit_id"] == held for b in pool):
            continue
        if not any(b["quarterly_capacity"] - b["used_this_quarter"] > 0 for b in pool):
            violations.append(f"vượt sức chứa: nháp nhắc {kind} nhưng không còn sức chứa quý {_io.quarter_of(today)}")
    rem_codes = sum(b["quarterly_capacity"] - b["used_this_quarter"] for b in bens if b["kind"] == "offer_code")
    for m in COUNT.finditer(text):
        n = int(m.group(1))
        if n > 1:
            violations.append(f"hứa {n} mã nhưng mỗi lead chỉ được 1 mã")
        elif n > rem_codes and not (held and any(b["benefit_id"] == held and b["kind"] == "offer_code" for b in bens)):
            violations.append(f"vượt sức chứa: hứa {n} mã, còn {rem_codes}")
    # trái lời hứa cũ qua số lượng đã nói trong tin out đã gửi
    prior = [int(m.group(1)) for msg in _io.read_jsonl(_io.conv_path(root, lead_id))
             if msg["direction"] == "out" and not msg.get("draft") for m in COUNT.finditer(msg["text"])]
    new = [int(m.group(1)) for m in COUNT.finditer(text)]
    if prior and new and set(new) != set(prior):
        violations.append(f"trái lời hứa cũ: trước đã nói {sorted(set(prior))} mã, nháp nói {sorted(set(new))}")
    promises = bool(mentioned_kinds or benefit_id or held or lead["status"] in ("negotiating", "agreed", "awaiting_post"))
    if lead.get("disclosure_required", True) and promises and not DISCLOSURE.search(text):
        violations.append("thiếu dòng công khai quảng cáo (#PR / 広告 / 광고) khi nói tới lợi ích")
    return {"ok": not violations, "violations": violations}


def save_draft(root, lead_id: str, text: str, label: str = "other", channel: str | None = None,
               ts: str | None = None) -> dict:
    lead = _io.load_lead(root, lead_id)
    hist = _io.read_jsonl(_io.conv_path(root, lead_id))
    ts = ts or _io.now_ts()
    if hist and ts < max(m["ts"] for m in hist):   # nháp không được đứng trước tin đã có
        ts = max(m["ts"] for m in hist)
    channel = channel or (hist[-1]["channel"] if hist else "x_dm")
    msg = {"schema_version": 1, "ts": ts, "direction": "out", "channel": channel,
           "app_id": lead["apps"][0], "text": text, "label": label, "source_url": None,
           "draft_of": None, "sent_by": "owner", "draft": True}
    _io.append_jsonl(_io.conv_path(root, lead_id), msg)
    return msg


def render_template(root, lead_id: str, situation: str, benefit_id: str | None = None) -> str:
    """Nháp từ mẫu templates/dm-<situation>.md theo ngôn ngữ lead (owner vẫn duyệt/sửa trước khi gửi)."""
    lead = _io.load_lead(root, lead_id)
    app_id = lead["apps"][0]
    app = _io.load_apps(root)[app_id]
    lang = templates.lang_for(lead["country"])
    held = benefit_id or (lead.get("commitment") or {}).get("benefit_id")
    ben = next((b for b in _io.load_benefits(root)["benefits"] if b["benefit_id"] == held), None)
    link = (lead.get("attribution") or {}).get("ct_param")
    url = f"{app.get('store_url', '')}?ct={link}" if link else app.get("store_url", "")
    return templates.render(situation, lang, handle=lead["handle"], app_name=app["name"],
                            benefit=templates.benefit_label(ben["kind"] if ben else None, lang, app["name"]),
                            link=url, price_model=app.get("price_model", ""))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="timi_growth.outreach.reply")
    _io.add_cli_root(ap)
    ap.add_argument("--lead", required=True)
    ap.add_argument("--check-draft", default=None)
    ap.add_argument("--benefit", default=None)
    ap.add_argument("--save", action="store_true", help="lưu nháp (draft:true) nếu qua kiểm tra")
    ap.add_argument("--label", default="other")
    ap.add_argument("--today", default=None)
    ap.add_argument("--ts", default=None)
    ap.add_argument("--template", default=None,
                    help="render mẫu dm-<tên> (interested|price|benefit|later|decline|thanks) theo ngôn ngữ lead")
    a = ap.parse_args(argv)
    root = _io.portfolio_root(a.root)
    try:
        if a.template:
            print(json.dumps({"draft_text": render_template(root, a.lead, a.template, a.benefit)},
                             ensure_ascii=False, indent=2))
            return 0
        if a.check_draft is None:
            print(json.dumps(context(root, a.lead, a.today), ensure_ascii=False, indent=2))
            return 0
        res = check_draft(root, a.lead, a.check_draft, a.benefit, a.today)
        if res["ok"] and a.save:
            res["saved"] = save_draft(root, a.lead, a.check_draft, a.label, ts=a.ts)["ts"]
    except (ValueError, FileNotFoundError) as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False))
        return 1
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
