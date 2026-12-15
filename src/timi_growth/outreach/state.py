"""O2: máy trạng thái lead (CONTRACT mục 2)."""
from __future__ import annotations

import argparse
import json
import sys

from . import _io, attribution

STATES = ["new", "queued", "sent", "replied", "no_reply", "negotiating", "agreed",
          "awaiting_post", "posted", "measured", "closed", "declined"]
FORWARD = {
    "new": {"queued"},
    "queued": {"sent"},
    "sent": {"replied", "no_reply"},
    "replied": {"negotiating"},
    "no_reply": {"replied"},          # trả lời muộn
    "negotiating": {"agreed"},
    "agreed": {"awaiting_post"},
    "awaiting_post": {"posted"},
    "posted": {"measured"},
    "measured": {"closed"},
    "closed": set(),
    "declined": set(),
}
TERMINAL = {"closed", "declined"}


class InvalidTransition(ValueError):
    pass


def can_transition(frm: str, to: str) -> bool:
    if frm not in FORWARD or to not in STATES:
        return False
    if frm in TERMINAL:
        return False
    return to in FORWARD[frm] or to in {"declined", "closed"}


def _reserve_benefit(root, commitment: dict) -> None:
    bid = commitment.get("benefit_id")
    if not bid:
        return
    data = _io.load_benefits(root)
    b = next((x for x in data["benefits"] if x["benefit_id"] == bid), None)
    if b is None:
        raise InvalidTransition(f"benefit {bid} không tồn tại")
    if b["used_this_quarter"] >= b["quarterly_capacity"]:
        raise InvalidTransition(f"benefit {bid} hết sức chứa quý")
    b["used_this_quarter"] += 1
    _io.save_benefits(root, data)


def apply(root, lead_id: str, to: str, ts: str | None = None, commitment: dict | None = None,
          note: str | None = None) -> dict:
    ts = ts or _io.now_ts()
    lead = _io.load_lead(root, lead_id)
    frm = lead["status"]
    if frm == to:
        return lead
    if not can_transition(frm, to):
        raise InvalidTransition(f"{lead_id}: không được chuyển {frm} -> {to}")
    if to == "agreed":
        c = commitment or lead.get("commitment")
        need = ("platform", "kind", "due_date", "app_id")
        if not c or any(not c.get(k) for k in need):
            raise InvalidTransition(f"agreed cần commitment đủ {need}")
        _reserve_benefit(root, c)
        lead["commitment"] = {**{"benefit_id": None}, **c}
    if to == "awaiting_post" and not lead.get("commitment"):
        raise InvalidTransition("awaiting_post cần commitment")
    lead["status"] = to
    lead["status_updated_at"] = ts
    if note:
        lead["notes"] = (lead.get("notes", "") + "\n" + note).strip()
    _io.save_lead(root, lead)
    if to == "agreed":
        attribution.ensure(root, lead_id, lead["commitment"]["app_id"], ts=ts)
        lead = _io.load_lead(root, lead_id)
    if to == "declined":
        nc = _io.load_no_contact(root)
        if not any(e.get("lead_id") == lead_id for e in nc["entries"]):
            nc["entries"].append({"lead_id": lead_id, "platform": lead["platform"], "handle": lead["handle"],
                                  "reason": "declined", "since": ts[:10], "expires": None})
            _io.write_yaml(root / "no_contact.yml", nc)
    return lead


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="timi_growth.outreach.state")
    _io.add_cli_root(ap)
    ap.add_argument("--lead", required=True)
    ap.add_argument("--to", required=True)
    ap.add_argument("--commitment", default=None, help="JSON {platform,kind,due_date,benefit_id,app_id}")
    ap.add_argument("--ts", default=None)
    a = ap.parse_args(argv)
    try:
        lead = apply(_io.portfolio_root(a.root), a.lead, a.to, a.ts,
                     json.loads(a.commitment) if a.commitment else None)
    except (InvalidTransition, FileNotFoundError, ValueError) as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False))
        return 1
    print(json.dumps({"lead_id": lead["lead_id"], "status": lead["status"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
