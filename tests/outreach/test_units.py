import pytest
from .helpers import raw_lead
from timi_growth.outreach import _io, attribution, ingest, log, monitor, activity, queue, reply, state

TODAY = "2026-12-05"
TS = "2026-12-05T10:00:00Z"


def seed(root, *leads):
    return ingest.ingest(root, "sampleapp", list(leads), today=TODAY, ts=TS)


def test_ingest_filters_and_scores(root):
    res = seed(root,
               raw_lead("good01"),
               raw_lead("tiny", followers=50),
               raw_lead("kr", country="KR"),
               raw_lead("en", language="en"),
               raw_lead("good01"),
               raw_lead("blocked01"),
               raw_lead("weak", followers=600, bio="", recent_posts=[], audience_tags=[]))
    ids = {a["lead_id"] for a in res["accepted"]}
    assert ids == {"x-good01"}
    reasons = {r["lead_id"]: r["reason"] for r in res["rejected"]}
    assert "followers" in reasons["x-tiny"] and "nước" in reasons["x-kr"]
    assert "ngôn ngữ" in reasons["x-en"] and reasons["x-blocked01"] == "no_contact"
    assert "điểm" in reasons["x-weak"]
    lead = _io.load_lead(root, "x-good01")
    assert lead["status"] == "new" and lead["score"] > 50 and lead["score_reasons"]


def test_g3_dedup_and_quarter_rule(root):
    seed(root, raw_lead("a1"))
    again = seed(root, raw_lead("a1"))
    assert "đã có" in again["rejected"][0]["reason"]
    # đã liên hệ trong quý, chưa trả lời -> bị chặn dù khác app (app khác thêm vào)
    lead = _io.load_lead(root, "x-a1")
    lead["last_contacted_at"] = "2026-11-20T00:00:00Z"
    _io.save_lead(root, lead)
    apps = _io.read_yaml(root / "apps.yml")
    apps["apps"].append({**apps["apps"][0], "app_id": "other", "name": "Other"})
    _io.write_yaml(root / "apps.yml", apps)
    res = ingest.ingest(root, "other", [raw_lead("a1")], today=TODAY, ts=TS)
    assert "1 lần/quý" in res["rejected"][0]["reason"]
    # nếu họ đã trả lời thì được thêm app
    _io.append_jsonl(_io.conv_path(root, "x-a1"), {"direction": "in", "text": "hi"})
    res = ingest.ingest(root, "other", [raw_lead("a1")], today=TODAY, ts=TS)
    assert res["accepted"] and _io.load_lead(root, "x-a1")["apps"] == ["sampleapp", "other"]


def test_g3_queue_blocks_no_contact_and_contacted(root):
    seed(root, raw_lead("ok1"), raw_lead("ok2"))
    for lid, flag in (("x-ok2", True),):
        lead = _io.load_lead(root, lid)
        lead["last_contacted_at"] = "2026-12-01T00:00:00Z"
        _io.save_lead(root, lead)
    nc = _io.load_no_contact(root)
    nc["entries"].append({"lead_id": "x-ok1", "platform": "x", "handle": "ok1", "reason": "spam",
                          "since": "2026-12-01", "expires": None})
    _io.write_yaml(root / "no_contact.yml", nc)
    q = queue.build(root, TODAY)
    assert q["items"] == []
    assert {s["lead_id"] for s in q["skipped"]} == {"x-ok1", "x-ok2"}


def test_queue_order_limit_benefit_capacity(root):
    seed(root, raw_lead("low", followers=600), raw_lead("hi1", followers=9000), raw_lead("hi2", followers=3000),
         raw_lead("hi3", followers=2000))
    q = queue.build(root, TODAY, limit=3)
    assert [i["rank"] for i in q["items"]] == [1, 2, 3]
    evs = [i["expected_value"] for i in q["items"]]
    assert evs == sorted(evs, reverse=True)
    assert len(q["items"]) == 3
    # sức chứa 2 -> chỉ 2 item đầu có benefit
    assert [i["benefit_id"] for i in q["items"]] == ["sampleapp-code-q4", "sampleapp-code-q4", None]
    assert all(i["draft_text"] and "?ct=ld-" in i["draft_text"] for i in q["items"])
    assert (root / "queue" / "dm_queue_2026-12-05.yml").exists()
    assert _io.load_lead(root, q["items"][0]["lead_id"])["status"] == "queued"


def test_attribution_unique_idempotent(root):
    seed(root, raw_lead("same"))
    a = attribution.ensure(root, "x-same", "sampleapp", ts=TS)
    b = attribution.ensure(root, "x-same", "sampleapp", offer_code="ABC123", ts=TS)
    assert a["ct_param"] == b["ct_param"] == "ld-same-sampleapp"
    assert b["offer_code"] == "ABC123"
    assert _io.load_lead(root, "x-same")["attribution"] == {"ct_param": "ld-same-sampleapp", "offer_code": "ABC123"}
    with pytest.raises(ValueError):
        attribution.ensure(root, "x-same", "nope")


def test_g4_invalid_transitions(root):
    seed(root, raw_lead("s1"))
    with pytest.raises(state.InvalidTransition):
        state.apply(root, "x-s1", "agreed", TS)            # new -> agreed
    with pytest.raises(state.InvalidTransition):
        log.log_message(root, "x-s1", "out", "hi")          # chưa queue
    assert not _io.conv_path(root, "x-s1").exists()          # tin sai không lọt vào lịch sử
    state.apply(root, "x-s1", "queued", TS)
    state.apply(root, "x-s1", "sent", TS)
    with pytest.raises(state.InvalidTransition):
        state.apply(root, "x-s1", "posted", TS)
    state.apply(root, "x-s1", "declined", TS)
    with pytest.raises(state.InvalidTransition):
        state.apply(root, "x-s1", "queued", TS)             # từ declined
    assert _io.load_no_contact(root)["entries"][-1]["lead_id"] == "x-s1"


def test_decline_message_marks_no_contact(root):
    seed(root, raw_lead("d1"))
    queue.build(root, TODAY)
    log.log_message(root, "x-d1", "out", "hello", ts=TS)
    r = log.log_message(root, "x-d1", "in", "no thanks", label="decline", ts="2026-12-06T01:00:00Z")
    assert r["status"] == "declined"
    assert _io.no_contact_hit(root, "x", "d1", "x-d1", "2026-12-07")


def test_agreed_requires_commitment_and_capacity(root):
    seed(root, raw_lead("c1"))
    queue.build(root, TODAY)
    log.log_message(root, "x-c1", "out", "hello", ts=TS)
    log.log_message(root, "x-c1", "in", "price?", label="question_price", ts=TS)
    assert _io.load_lead(root, "x-c1")["status"] == "negotiating"
    with pytest.raises(state.InvalidTransition):
        state.apply(root, "x-c1", "agreed", TS)
    full = _io.load_benefits(root)
    full["benefits"][0]["used_this_quarter"] = 2
    _io.save_benefits(root, full)
    c = {"platform": "x", "kind": "post", "due_date": "2026-12-12", "benefit_id": "sampleapp-code-q4", "app_id": "sampleapp"}
    with pytest.raises(state.InvalidTransition):
        state.apply(root, "x-c1", "agreed", TS, commitment=c)


def _negotiating(root, handle="r1"):
    seed(root, raw_lead(handle))
    queue.build(root, TODAY)
    lid = f"x-{handle}"
    log.log_message(root, lid, "out", "hello", ts=TS)
    log.log_message(root, lid, "in", "いくら?", label="question_price", ts=TS)
    return lid


def test_g5_reply_draft_checks(root):
    lid = _negotiating(root)
    ctx = reply.context(root, lid, TODAY)
    assert ctx["history"] and ctx["benefits_available"][0]["remaining"] == 2
    ok = reply.check_draft(root, lid, "基本は無料です。Pro無料コードをお送りします。#PR 表記をお願いします。", today=TODAY)
    assert ok["ok"], ok
    over = reply.check_draft(root, lid, "コード5個差し上げます #PR", today=TODAY)
    assert not over["ok"] and any("mã" in v for v in over["violations"])
    nodisc = reply.check_draft(root, lid, "Pro無料コードをお送りします。", today=TODAY)
    assert not nodisc["ok"] and any("công khai" in v for v in nodisc["violations"])
    # hết sức chứa
    b = _io.load_benefits(root)
    b["benefits"][0]["used_this_quarter"] = 2
    _io.save_benefits(root, b)
    gone = reply.check_draft(root, lid, "オファーコードを差し上げます #PR", today=TODAY)
    assert not gone["ok"] and any("sức chứa" in v for v in gone["violations"])
    bad_id = reply.check_draft(root, lid, "x #PR", benefit_id="nope", today=TODAY)
    assert not bad_id["ok"]


def test_reply_contradicts_prior_promise(root):
    lid = _negotiating(root, "p1")
    log.log_message(root, lid, "out", "Pro 1コード差し上げます #PR", ts="2026-12-05T11:00:00Z")
    r = reply.check_draft(root, lid, "2コード差し上げます #PR", today=TODAY)
    assert not r["ok"]
    saved = reply.save_draft(root, lid, "ok", ts="2026-12-05T12:00:00Z")
    assert saved["draft"] is True and saved["direction"] == "out"


def test_monitor_activity_flow(root):
    lid = _negotiating(root, "m1")
    c = {"platform": "x", "kind": "post", "due_date": "2026-12-10", "benefit_id": "sampleapp-code-q4", "app_id": "sampleapp"}
    state.apply(root, lid, "agreed", TS, commitment=c)
    assert _io.load_benefits(root)["benefits"][0]["used_this_quarter"] == 1
    assert _io.load_lead(root, lid)["attribution"]["ct_param"] == "ld-m1-sampleapp"
    state.apply(root, lid, "awaiting_post", TS)
    assert monitor.scan(root, "2026-12-10")["count"] == 0
    od = monitor.scan(root, "2026-12-11")["actions"]
    assert [a["action"] for a in od] == ["overdue_post"]
    with pytest.raises(ValueError):
        activity.add_activity(root, lid, "post", "x", "https://x.com/m1/1", "lead_link", None)
    activity.add_activity(root, lid, "post", "x", "https://x.com/m1/1", "lead_link", False,
                          ts="2026-12-11T09:00:00Z")
    assert _io.load_lead(root, lid)["status"] == "posted"
    acts = {a["action"] for a in monitor.scan(root, "2026-12-12")["actions"]}
    assert {"fix_disclosure", "capture_24h", "thank"} <= acts
    activity.add_metric(root, lid, "https://x.com/m1/1", "24h", views=100, captured_at="2026-12-12T09:00:00Z")
    with pytest.raises(ValueError):
        activity.add_metric(root, lid, "https://x.com/m1/1", "24h")
    acts = {a["action"] for a in monitor.scan(root, "2026-12-12")["actions"]}
    assert "capture_24h" not in acts
    activity.add_metric(root, lid, "https://x.com/m1/1", "7d", views=900, captured_at="2026-12-18T09:00:00Z")
    assert _io.load_lead(root, lid)["status"] == "measured"
