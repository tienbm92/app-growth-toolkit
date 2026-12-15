"""View chỉ-đọc: profile, ledger, recontact."""
import json
import subprocess
import sys
from pathlib import Path

from timi_growth.outreach import _io, ledger, profile, recontact

SRC = str(Path(__file__).resolve().parents[2] / "src")
TODAY = "2026-12-10"


def mk_lead(root, handle, status="new", **kw):
    lead = {"schema_version": 1, "lead_id": f"x-{handle}", "platform": "x", "handle": handle,
            "profile_url": f"https://x.com/{handle}", "country": "JP", "audience_tags": ["students-jp"],
            "followers": 4200, "score": 70, "score_reasons": [], "apps": ["sampleapp"], "status": status,
            "status_updated_at": "2026-12-01T00:00:00Z", "last_contacted_at": None, "next_check": None,
            "commitment": None, "attribution": None, "disclosure_required": True, "notes": "ghi chú"}
    lead.update(kw)
    _io.save_lead(root, lead)
    return lead


def msg(root, lid, ts, direction, label="other", text="x", **kw):
    _io.append_jsonl(_io.conv_path(root, lid), {"schema_version": 1, "ts": ts, "direction": direction,
                     "channel": "x_dm", "app_id": "sampleapp", "text": text, "label": label, **kw})


def post(root, lid, ts, url, ok=True, metrics=()):
    _io.append_jsonl(_io.activity_path(root, lid), {
        "schema_version": 1, "ts": ts, "kind": "post", "platform": "x", "url": url, "detected_by": "lead_link",
        "disclosure_ok": ok, "evidence_path": None,
        "metrics": [{"captured_at": ts, "window": w, "views": v, "likes": 1, "comments": 0, "shares": 0,
                     "source": "lead_screenshot"} for w, v in metrics]})


COMMIT = {"platform": "x", "kind": "post", "due_date": "2026-12-08", "benefit_id": "sampleapp-code-q4",
          "app_id": "sampleapp"}


def seed_active(root):
    mk_lead(root, "act1", "awaiting_post", commitment=COMMIT, last_contacted_at="2026-12-01T00:00:00Z",
            attribution={"ct_param": "ld-act1-sampleapp", "offer_code": "AB12"})
    msg(root, "x-act1", "2026-12-01T00:00:00Z", "out", "intro")
    msg(root, "x-act1", "2026-12-02T00:00:00Z", "in", "interested")
    msg(root, "x-act1", "2026-12-03T00:00:00Z", "out", "other", draft=True)
    _io.write_yaml(root / "attribution.yml", {"schema_version": 1, "links": [{
        "lead_id": "x-act1", "app_id": "sampleapp", "ct_param": "ld-act1-sampleapp", "offer_code": "AB12",
        "product_page_url": "https://apps.apple.com/app/id1?ppid=PP1&ct=ld-act1-sampleapp", "created_at": "t"}]})
    _io.write_yaml(root / "cpp.yml", {"schema_version": 1, "pages": [{"cpp_id": "sampleapp-cpp-1", "ppid": "PP1"}]})
    b = _io.load_benefits(root)
    b["benefits"][0]["used_this_quarter"] = 1
    _io.save_benefits(root, b)
    snap = root / "snapshots" / "2026-12-09"
    snap.mkdir(parents=True)
    (snap / "sampleapp.json").write_text(json.dumps({"asc": {"downloads_by_ct": {"ld-act1-sampleapp": 7}}}))


def test_profile_360(root):
    seed_active(root)
    post(root, "x-act1", "2026-12-05T09:00:00Z", "https://x.com/a/1", True, [("24h", 100), ("7d", 900)])
    r = profile.build(root, "x-act1", TODAY)
    assert r["lead"]["handle"] == "act1" and r["lead"]["status"] == "awaiting_post"
    c = r["conversation"]
    assert (c["in_count"], c["out_count"], c["last_label"]) == (1, 1, "interested")
    assert len(c["pending_drafts"]) == 1
    p = r["promises"]
    assert p["offer_code"] == "AB12" and p["ct_param"] == "ld-act1-sampleapp" and p["cpp_id"] == "sampleapp-cpp-1"
    assert p["benefit"]["benefit_id"] == "sampleapp-code-q4"
    assert set(r["posts"][0]["metrics"]) == {"24h", "7d"} and r["posts"][0]["disclosure_ok"]
    assert r["downloads_by_ct"] == 7
    assert r["contact_rights"]["contacted_quarters"] == ["2026-Q4"]
    assert r["contact_rights"]["can_contact_from"] == TODAY   # họ đã trả lời nên không bị chặn 1 lần/quý
    acts = {a["action"] for a in r["next_actions"]}
    assert {"owner_review_draft", "capture_3d", "overdue_post"} <= acts


def test_profile_no_contact_and_reply_needed(root):
    mk_lead(root, "blocked01", "sent")
    msg(root, "x-blocked01", "2026-12-02T00:00:00Z", "in", "question_price")
    r = profile.build(root, "x-blocked01", TODAY)
    assert r["contact_rights"]["in_no_contact"] and r["contact_rights"]["can_contact_from"] is None
    acts = {a["action"] for a in r["next_actions"]}
    assert {"do_not_contact", "reply_needed"} <= acts
    assert "# Hồ sơ x-blocked01" in profile.to_md(r)


def test_profile_missing_lead(root):
    assert profile.main(["--root", str(root), "--lead", "x-nope"]) == 1


def test_ledger_totals_and_warnings(root):
    seed_active(root)
    mk_lead(root, "noattr", "agreed", commitment=COMMIT)
    mk_lead(root, "other", "agreed", commitment={**COMMIT, "benefit_id": "ghost"})
    mk_lead(root, "plain", "new")        # không commitment -> không có dòng
    post(root, "x-act1", "2026-12-08T09:00:00Z", "https://x.com/a/1", True, [("24h", 100)])
    r = ledger.build(root, TODAY)
    assert {x["lead_id"] for x in r["rows"]} == {"x-act1", "x-noattr", "x-other"}
    row = next(x for x in r["rows"] if x["lead_id"] == "x-act1")
    assert row["offer_code"] == "AB12" and row["cpp_id"] == "sampleapp-cpp-1" and row["posted"]
    assert row["downloads_by_ct"] == 7 and row["latest_metric"]["views"] == 100
    t = r["totals"][0]
    assert (t["capacity"], t["used"], t["remaining"]) == (2, 1, 1) and set(t["holders"]) == {"x-act1", "x-noattr"}
    types = {(w["type"], w["lead_id"]) for w in r["warnings"]}
    assert ("missing_attribution", "x-noattr") in types and ("missing_offer_code", "x-noattr") in types
    assert ("unknown_benefit", "x-other") in types
    b = _io.load_benefits(root)
    b["benefits"][0]["used_this_quarter"] = 3
    _io.save_benefits(root, b)
    assert any(w["type"] == "over_capacity" for w in ledger.build(root, TODAY)["warnings"])
    # bộ lọc
    assert ledger.build(root, TODAY, app="nope")["rows"] == []
    assert len(ledger.build(root, TODAY, benefit="sampleapp-code-q4")["rows"]) == 2
    assert len(ledger.build(root, TODAY, quarter="2027-Q1")["rows"]) == 0
    assert "## Theo benefit" in ledger.to_md(r)


def test_recontact_groups_and_rules(root):
    # đã đăng tốt (quý trước), số đo cao
    mk_lead(root, "good", "posted", score=60, last_contacted_at="2026-08-01T00:00:00Z")
    msg(root, "x-good", "2026-08-01T00:00:00Z", "out", "intro")
    msg(root, "x-good", "2026-08-05T00:00:00Z", "in", "interested")
    post(root, "x-good", "2026-09-01T00:00:00Z", "https://x.com/g/1", True, [("7d", 800)])
    mk_lead(root, "better", "closed", score=40, last_contacted_at="2026-07-01T00:00:00Z")
    msg(root, "x-better", "2026-07-01T00:00:00Z", "out", "intro")
    post(root, "x-better", "2026-07-10T00:00:00Z", "https://x.com/b/1", True, [("7d", 5000)])
    mk_lead(root, "silent", "no_reply", score=80, last_contacted_at="2026-09-20T00:00:00Z")
    msg(root, "x-silent", "2026-09-20T00:00:00Z", "out", "intro")
    # loại: declined, liên hệ trong quý hiện tại, no_contact còn hiệu lực, chưa từng liên hệ
    mk_lead(root, "dec", "declined", last_contacted_at="2026-08-01T00:00:00Z")
    msg(root, "x-dec", "2026-08-01T00:00:00Z", "out", "intro")
    mk_lead(root, "now", "no_reply", last_contacted_at="2026-12-01T00:00:00Z")
    msg(root, "x-now", "2026-12-01T00:00:00Z", "out", "intro")
    mk_lead(root, "blocked01", "no_reply", last_contacted_at="2026-08-01T00:00:00Z")
    msg(root, "x-blocked01", "2026-08-01T00:00:00Z", "out", "intro")
    mk_lead(root, "fresh", "new")
    # no_contact hết hạn thì được
    nc = _io.load_no_contact(root)
    nc["entries"].append({"lead_id": "x-expired", "platform": "x", "handle": "expired", "reason": "spam",
                          "since": "2026-01-01", "expires": "2026-06-30"})
    _io.write_yaml(root / "no_contact.yml", nc)
    mk_lead(root, "expired", "no_reply", score=50, last_contacted_at="2026-05-01T00:00:00Z")
    msg(root, "x-expired", "2026-05-01T00:00:00Z", "out", "intro")
    before = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
    r = recontact.build(root, TODAY)
    assert {p: p.read_bytes() for p in root.rglob("*") if p.is_file()} == before   # chỉ đọc
    g = {x["group"]: [l["lead_id"] for l in x["leads"]] for x in r["groups"]}
    assert g["measured_closed"] == ["x-better"]
    assert g["no_reply"] == ["x-silent", "x-expired"]      # score 80 trước 50
    assert g["posted_well"] == ["x-good"]
    skipped = {s["lead_id"] for s in r["skipped"]}
    assert {"x-dec", "x-now", "x-blocked01"} <= skipped and "x-fresh" not in skipped
    assert r["count"] == 4
    assert "## no_reply" in recontact.to_md(r)


def test_recontact_ranks_by_metric(root):
    for h, v in (("a", 100), ("b", 900)):
        mk_lead(root, h, "measured", last_contacted_at="2026-08-01T00:00:00Z")
        msg(root, f"x-{h}", "2026-08-01T00:00:00Z", "out", "intro")
        post(root, f"x-{h}", "2026-08-10T00:00:00Z", f"https://x.com/{h}/1", True, [("7d", v)])
    r = recontact.build(root, TODAY)
    mc = next(x for x in r["groups"] if x["group"] == "measured_closed")
    assert [l["lead_id"] for l in mc["leads"]] == ["x-b", "x-a"] and mc["leads"][0]["rank"] == 1


def run(root, mod, *args):
    p = subprocess.run([sys.executable, "-m", f"timi_growth.outreach.{mod}", "--root", str(root), *args],
                       capture_output=True, text=True, env={"PYTHONPATH": SRC, "PATH": ""})
    assert p.returncode == 0, p.stdout + p.stderr
    return p.stdout


def test_cli_json_and_md(root):
    seed_active(root)
    assert json.loads(run(root, "profile", "--lead", "x-act1", "--today", TODAY))["lead_id"] == "x-act1"
    assert run(root, "profile", "--lead", "x-act1", "--today", TODAY, "--format", "md").startswith("# Hồ sơ")
    assert json.loads(run(root, "ledger", "--today", TODAY, "--app", "sampleapp"))["totals"]
    assert run(root, "ledger", "--format", "md").startswith("# Sổ cái")
    assert json.loads(run(root, "recontact", "--today", TODAY))["quarter"] == "2026-Q4"
    assert run(root, "recontact", "--today", TODAY, "--format", "md").startswith("# Liên hệ lại")
