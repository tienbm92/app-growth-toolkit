"""Hồ sơ 360° một lead (chỉ đọc): lead, hội thoại, lời hứa, bài đăng, quyền liên hệ, việc gợi ý cho agent."""
from __future__ import annotations

import argparse
import json
import sys

from . import _io, _view, monitor

LEAD_FIELDS = ("platform", "handle", "profile_url", "country", "followers", "audience_tags", "score",
               "notes", "status", "apps")


def _conversation(root, lead_id: str) -> dict:
    rows = _io.read_jsonl(_io.conv_path(root, lead_id))
    sent = [m for m in rows if not m.get("draft")]
    replaced = {m.get("draft_of") for m in sent if m.get("draft_of")}
    drafts = [m for m in rows if m.get("draft") and m["ts"] not in replaced]
    last = max(sent, key=lambda m: m["ts"]) if sent else None
    return {
        "in_count": sum(1 for m in sent if m["direction"] == "in"),
        "out_count": sum(1 for m in sent if m["direction"] == "out"),
        "last_message": ({k: last.get(k) for k in ("ts", "direction", "label", "text")} if last else None),
        "last_label": last.get("label") if last else None,
        "pending_drafts": [{"ts": d["ts"], "label": d.get("label"), "text": d["text"]} for d in drafts],
    }


def _promises(root, lead: dict, today: str) -> dict:
    c = lead.get("commitment") or None
    bid = (c or {}).get("benefit_id")
    ben = next((b for b in _io.load_benefits(root)["benefits"] if b["benefit_id"] == bid), None) if bid else None
    app_id = (c or {}).get("app_id") or (lead.get("apps") or [None])[0]
    link = _view.link_for(_view.attribution_links(root), lead["lead_id"], app_id)
    return {
        "commitment": c,
        "benefit": ({k: ben[k] for k in ("benefit_id", "kind", "description", "quarter", "quarterly_capacity",
                                         "used_this_quarter")} if ben else None),
        "offer_code": (link or {}).get("offer_code") or (lead.get("attribution") or {}).get("offer_code"),
        "ct_param": (link or {}).get("ct_param") or (lead.get("attribution") or {}).get("ct_param"),
        "cpp_id": _view.cpp_id_of(root, link),
        "product_page_url": (link or {}).get("product_page_url"),
    }


def _contact_rights(root, lead: dict, today: str) -> dict:
    hit = _io.no_contact_hit(root, lead["platform"], lead["handle"], lead["lead_id"], today)
    quarters = _view.contact_quarters(root, lead)
    q = _io.quarter_of(today)
    if hit:
        can_from, why = None, f"no_contact ({hit.get('reason')}, since {hit.get('since')}, expires {hit.get('expires')})"
    elif _io.contacted_this_quarter(root, lead, today):
        can_from, why = _view.quarter_start(_view.next_quarter(q)), f"đã liên hệ {q}, chưa được trả lời (1 lần/quý)"
    else:
        can_from, why = today, "được phép"
    return {"in_no_contact": bool(hit), "no_contact_entry": hit, "contacted_quarters": quarters,
            "current_quarter": q, "can_contact_from": can_from, "reason": why}


def _next_actions(root, lead: dict, conv: dict, promises: dict, rights: dict, posts: list[dict],
                  today: str) -> list[dict]:
    acts = []

    def add(action, detail, due=None):
        acts.append({"action": action, "detail": detail, "due": due})

    if rights["in_no_contact"]:
        add("do_not_contact", rights["reason"])
    for d in conv["pending_drafts"]:
        add("owner_review_draft", f"có nháp chờ owner duyệt/gửi (ts {d['ts']})", d["ts"][:10])
    last = conv["last_message"]
    if last and last["direction"] == "in" and not conv["pending_drafts"] and lead["status"] not in (
            "declined", "closed"):
        add("reply_needed", f"tin cuối của lead chưa trả lời (nhãn {last.get('label')}): soạn nháp bằng outreach.reply",
            last["ts"][:10])
    for a in monitor.scan(root, today)["actions"]:
        if a["lead_id"] == lead["lead_id"]:
            add(a["action"], a["detail"], a["due"])
    c = promises["commitment"]
    if c and lead["status"] in ("agreed", "awaiting_post", "posted", "measured"):
        if not promises["ct_param"]:
            add("missing_attribution", "có commitment nhưng chưa có ct_param: chạy outreach.attribution")
        b = promises["benefit"]
        if b and b["kind"] == "offer_code" and not promises["offer_code"]:
            add("missing_offer_code", "benefit offer_code nhưng chưa gắn mã: owner tạo mã trong ASC rồi gắn bằng attribution")
    return acts


def build(root, lead_id: str, today: str | None = None) -> dict:
    today = today or _io.today_str()
    lead = _io.load_lead(root, lead_id)
    conv = _conversation(root, lead_id)
    promises = _promises(root, lead, today)
    posts = _view.posts_of(root, lead_id)
    app_id = (lead.get("commitment") or {}).get("app_id") or (lead.get("apps") or [None])[0]
    by_ct = _view.downloads_by_ct(root, app_id, today) if app_id else {}
    ct = promises["ct_param"]
    rights = _contact_rights(root, lead, today)
    return {
        "lead_id": lead_id, "today": today,
        "lead": {k: lead.get(k) for k in LEAD_FIELDS},
        "conversation": conv,
        "promises": promises,
        "posts": posts,
        "downloads_by_ct": (by_ct.get(ct) if ct and by_ct else None),
        "contact_rights": rights,
        "next_actions": _next_actions(root, lead, conv, promises, rights, posts, today),
    }


def to_md(r: dict) -> str:
    l, c, p, rt = r["lead"], r["conversation"], r["promises"], r["contact_rights"]
    out = [f"# Hồ sơ {r['lead_id']} ({r['today']})", "",
           f"- {l['platform']} @{l['handle']} · {l['country']} · {l['followers']} followers · score {l['score']} · "
           f"status **{l['status']}** · apps {', '.join(l['apps'] or [])}",
           f"- Link: {_view.cell(l['profile_url'])} · audience: {', '.join(l['audience_tags'] or []) or '-'}",
           f"- Ghi chú: {_view.cell(l['notes'])}", "", "## Hội thoại",
           f"- Tin vào/ra: {c['in_count']}/{c['out_count']} · nhãn cuối: {_view.cell(c['last_label'])}"]
    if c["last_message"]:
        out.append(f"- Tin cuối ({c['last_message']['direction']}, {c['last_message']['ts']}): {_view.cell(c['last_message']['text'])}")
    out += [f"- Nháp chưa gửi: {d['ts']} — {_view.cell(d['text'])}" for d in c["pending_drafts"]] or ["- Nháp chưa gửi: không"]
    out += ["", "## Lời hứa / benefit",
            f"- Commitment: {_view.cell(p['commitment'])}",
            f"- Benefit: {_view.cell(p['benefit'])}",
            f"- offer_code: {_view.cell(p['offer_code'])} · ct_param: {_view.cell(p['ct_param'])} · cpp: {_view.cell(p['cpp_id'])}",
            f"- Lượt tải theo ct: {_view.cell(r['downloads_by_ct'])}", "", "## Bài đăng"]
    out.append(_view.md_table(["url", "kind", "disclosure", "24h", "3d", "7d"], [
        [x["url"], x["kind"], x["disclosure_ok"]] + [
            (f"{x['metrics'][w]['views']}v/{x['metrics'][w]['likes']}l" if w in x["metrics"] else None)
            for w in ("24h", "3d", "7d")] for x in r["posts"]]))
    out += ["## Quyền liên hệ",
            f"- {rt['reason']} · quý đã liên hệ: {', '.join(rt['contacted_quarters']) or '-'} · "
            f"được liên hệ lại từ: {_view.cell(rt['can_contact_from'])}", "", "## Việc gợi ý (next_actions)"]
    out += [f"- **{a['action']}**: {a['detail']} (hạn {_view.cell(a['due'])})" for a in r["next_actions"]] or ["- (không)"]
    return "\n".join(out) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="timi_growth.outreach.profile")
    _view.add_view_args(ap)
    ap.add_argument("--lead", required=True)
    a = ap.parse_args(argv)
    try:
        res = build(_io.portfolio_root(a.root), a.lead, a.today)
    except (ValueError, FileNotFoundError) as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False))
        return 1
    print(_view.emit(res, a.format, to_md))
    return 0


if __name__ == "__main__":
    sys.exit(main())
