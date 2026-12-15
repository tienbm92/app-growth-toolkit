"""O2: ghi tin vào conversations/ + tự đổi trạng thái hợp lệ."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import timedelta

from . import _io, config, state

LABELS = {"intro", "interested", "question_price", "question_benefit", "decline", "silent",
          "thanks", "reminder", "other"}
CHANNELS = {"x_dm", "ig_dm", "email", "comment"}
NEGOTIATE = {"interested", "question_price", "question_benefit"}
DEFAULT_CHANNEL = {"x": "x_dm", "instagram": "ig_dm"}


def log_message(root, lead_id: str, direction: str, text: str, label: str | None = None,
                channel: str | None = None, app_id: str | None = None, ts: str | None = None,
                source_url: str | None = None, draft_of: str | None = None) -> dict:
    ts = ts or _io.now_ts()
    lead = _io.load_lead(root, lead_id)
    label = label or ("intro" if direction == "out" and lead["status"] == "queued" else "other")
    if label not in LABELS:
        raise ValueError(f"label không hợp lệ: {label}")
    channel = channel or DEFAULT_CHANNEL.get(lead["platform"], "email")
    if channel not in CHANNELS:
        raise ValueError(f"channel không hợp lệ: {channel}")
    if direction == "out" and lead["status"] == "new":
        raise state.InvalidTransition("lead còn 'new': phải qua queue trước khi gửi")
    if direction == "out" and lead["status"] in state.TERMINAL:
        raise state.InvalidTransition(f"lead đã {lead['status']}, không gửi thêm")
    status = lead["status"]
    hist = _io.read_jsonl(_io.conv_path(root, lead_id))
    sent_out = [m for m in hist if m["direction"] == "out" and not m.get("draft")]
    if direction == "out":
        if _io.no_contact_hit(root, lead["platform"], lead["handle"], lead_id, ts[:10]):
            raise ValueError(f"{lead_id} nằm trong no_contact.yml: không được gửi tin")
        replied = any(m["direction"] == "in" for m in hist)
        if label == "intro" and not replied and any(
                m.get("label") == "intro" and _io.quarter_of(m["ts"]) == _io.quarter_of(ts) for m in sent_out):
            raise ValueError(f"{lead_id}: đã liên hệ trong {_io.quarter_of(ts)} và chưa được trả lời (1 lần/quý)")
        if label == "reminder" and any(m.get("label") == "reminder" for m in sent_out):
            raise ValueError(f"{lead_id}: đã nhắc 1 lần, không nhắc thêm")
    if draft_of is not None and not any(m.get("draft") and m["ts"] == draft_of for m in hist):
        raise ValueError(f"không có nháp ts={draft_of} trong conversations/{lead_id}.jsonl")
    msg = {
        "schema_version": 1, "ts": ts, "direction": direction, "channel": channel,
        "app_id": app_id or (lead["apps"][0] if lead.get("apps") else None), "text": text, "label": label,
        "source_url": source_url, "draft_of": draft_of,
        "sent_by": "owner" if direction == "out" else "lead",
    }
    if direction == "out" and status == "queued":
        state.apply(root, lead_id, "sent", ts)
        lead = _io.load_lead(root, lead_id)
        lead["last_contacted_at"] = ts
        lead["next_check"] = (_io.date_of(ts) + timedelta(days=config.FOLLOW_UP_DAYS)).isoformat()
        _io.save_lead(root, lead)
    elif direction == "in":
        if status in ("sent", "no_reply"):
            state.apply(root, lead_id, "replied", ts)
            status = "replied"
        if label == "decline" and status not in state.TERMINAL:
            state.apply(root, lead_id, "declined", ts)
        elif label in NEGOTIATE and status == "replied":
            state.apply(root, lead_id, "negotiating", ts)
    _io.append_jsonl(_io.conv_path(root, lead_id), msg)
    return {"lead_id": lead_id, "status": _io.load_lead(root, lead_id)["status"], "message": msg}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="timi_growth.outreach.log")
    _io.add_cli_root(ap)
    ap.add_argument("--lead", required=True)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--in", dest="inbound", action="store_true")
    g.add_argument("--out", dest="outbound", action="store_true")
    ap.add_argument("--text", required=True)
    ap.add_argument("--label", default=None)
    ap.add_argument("--channel", default=None)
    ap.add_argument("--app", default=None)
    ap.add_argument("--ts", default=None)
    ap.add_argument("--draft-of", default=None, help="ts của nháp (draft:true) mà tin gửi này thay thế")
    a = ap.parse_args(argv)
    try:
        res = log_message(_io.portfolio_root(a.root), a.lead, "in" if a.inbound else "out", a.text,
                          a.label, a.channel, a.app, a.ts, draft_of=a.draft_of)
    except (ValueError, FileNotFoundError) as e:   # InvalidTransition là ValueError
        print(json.dumps({"error": str(e)}, ensure_ascii=False))
        return 1
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
