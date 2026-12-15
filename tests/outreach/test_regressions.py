"""Hồi quy cho lỗi tìm được khi chạy E2E workflow (handoff 12)."""
import json

import pytest
import yaml

from .helpers import raw_lead
from timi_growth.outreach import _io, ingest, log, queue, reply, state, templates
from timi_growth.analytics import report

TODAY = "2026-12-05"
TS = "2026-12-05T10:00:00Z"


def seed(root, *leads, app="sampleapp"):
    return ingest.ingest(root, app, list(leads), today=TODAY, ts=TS)


def add_kids_app(root):
    d = yaml.safe_load((root / "apps.yml").read_text())
    d["apps"].append({"app_id": "demotimer", "name": "DemoTimer", "asc_id": "1000000001", "bundle_id": "example-studio.DemoTimer",
                      "status": "live", "countries": ["US"], "languages": ["en"], "audiences": ["students-jp"],
                      "seed_keywords": ["kids screen time"], "flags": ["kids"],
                      "store_url": "https://apps.apple.com/app/id6840658250"})
    (root / "apps.yml").write_text(yaml.safe_dump(d, allow_unicode=True))


def us(handle, bio, **kw):
    return raw_lead(handle, country="US", language="en", bio=bio, audience_tags=["students-jp"],
                    recent_posts=[{"text": "kids screen time", "ts": "2026-12-03T10:00:00Z"}], **kw)


# --- kids ---
def test_kids_ingest_rejects_minors_keeps_parents(root):
    add_kids_app(root)
    res = seed(root, us("mom1", "mom of two, parenting tips"), us("kid1", "I am 10 years old gamer, 5th grade"),
               us("teen1", "high school student"), us("age1", "I'm 15 and love games"),
               us("flag1", "hello", targets_children=True), us("dad1", "I'm 34, dad of 2"), app="demotimer")
    assert {a["lead_id"] for a in res["accepted"]} == {"x-mom1", "x-dad1"}
    why = {r["lead_id"]: r["reason"] for r in res["rejected"]}
    assert all(why[k].startswith("kids:") for k in ("x-kid1", "x-teen1", "x-age1", "x-flag1"))


def test_non_kids_app_does_not_apply_minor_filter(root):
    res = seed(root, raw_lead("student1", bio="高校生 暗記"))   # sampleapp: học sinh JP là đối tượng đúng
    assert [a["lead_id"] for a in res["accepted"]] == ["x-student1"]


def test_kids_draft_check(root):
    add_kids_app(root)
    seed(root, us("mom1", "mom of two"), app="demotimer")
    r = reply.check_draft(root, "x-mom1", "Hey kids! Download DemoTimer and set your own timer", today=TODAY)
    assert not r["ok"] and any("kids" in v for v in r["violations"])
    r = reply.check_draft(root, "x-mom1", "Send me a photo of your child using it", today=TODAY)
    assert not r["ok"] and any("dữ liệu trẻ em" in v for v in r["violations"])
    assert reply.check_draft(root, "x-mom1", "Happy to answer questions about the app.", today=TODAY)["ok"]


def test_kids_queue_bucket_limit(root):
    add_kids_app(root)
    seed(root, *[us(f"p{i:02d}", "parent of 2") for i in range(12)], app="demotimer")
    res = queue.build(root, "2026-12-06")
    assert len(res["items"]) == 10      # x-US-kids = 10/ngày (CONTRACT v1.1)
    assert any("giới hạn" in s["reason"] for s in res["skipped"])


# --- DM nháp: ngôn ngữ lợi ích ---
def test_intro_uses_localized_benefit_label_not_internal_description(root):
    seed(root, raw_lead("jp01"))
    item = queue.build(root, "2026-12-06")["items"][0]
    assert "オファーコード" in item["draft_text"] and "mở Pro" not in item["draft_text"]


def test_intro_without_benefit_has_no_dangling_sentence(root):
    seed(root, raw_lead("jp01"))
    b = _io.load_benefits(root)
    b["benefits"][0]["used_this_quarter"] = 2
    _io.save_benefits(root, b)
    item = queue.build(root, "2026-12-06")["items"][0]
    assert item["benefit_id"] is None and "をご用意できます" not in item["draft_text"]


@pytest.mark.parametrize("country,needle", [("VN", "Chào"), ("TW", "您好"), ("KR", "안녕"), ("US", "Hi ")])
def test_templates_cover_all_countries(country, needle):
    lang = templates.lang_for(country)
    for sit in ("intro", "intro-plain", "interested", "price", "benefit", "later", "decline", "thanks"):
        assert templates.render(sit, lang, handle="h", app_name="A", benefit="b", link="l", price_model="p")
    assert needle in templates.render("intro", lang, handle="h", app_name="A", benefit="b", link="l")


def test_reply_template_cli_renders_in_lead_language(root):
    seed(root, raw_lead("jp01"))
    assert "さん" in reply.render_template(root, "x-jp01", "thanks")


# --- queue + no_contact ---
def test_queue_closes_new_lead_found_in_no_contact(root):
    seed(root, raw_lead("later01"))
    nc = _io.load_no_contact(root)
    nc["entries"].append({"lead_id": "x-later01", "platform": "x", "handle": "later01", "reason": "requested",
                          "since": TODAY, "expires": None})
    _io.write_yaml(root / "no_contact.yml", nc)
    res = queue.build(root, "2026-12-06")
    assert res["items"] == [] and res["skipped"][0]["reason"] == "no_contact"
    assert _io.load_lead(root, "x-later01")["status"] == "closed"
    from timi_growth.registry.validate import validate
    assert validate(root) == []


# --- log ---
def _sent(root, handle="a01"):
    seed(root, raw_lead(handle))
    queue.build(root, "2026-12-06")
    lid = f"x-{handle}"
    log.log_message(root, lid, "out", "intro #PR", label="intro", ts="2026-12-06T09:00:00Z")
    return lid


def test_log_rejects_second_intro_same_quarter_without_reply(root):
    lid = _sent(root)
    with pytest.raises(ValueError, match="1 lần/quý"):
        log.log_message(root, lid, "out", "again #PR", label="intro", ts="2026-12-09T09:00:00Z")


def test_log_second_intro_allowed_after_reply(root):
    lid = _sent(root)
    log.log_message(root, lid, "in", "hi", label="other", ts="2026-12-07T09:00:00Z")
    log.log_message(root, lid, "out", "again #PR", label="intro", ts="2026-12-09T09:00:00Z")


def test_log_rejects_out_to_no_contact_and_second_reminder(root):
    lid = _sent(root)
    log.log_message(root, lid, "out", "ping", label="reminder", ts="2026-12-13T09:00:00Z")
    with pytest.raises(ValueError, match="nhắc 1 lần"):
        log.log_message(root, lid, "out", "ping2", label="reminder", ts="2026-12-14T09:00:00Z")
    nc = _io.load_no_contact(root)
    nc["entries"].append({"lead_id": lid, "platform": "x", "handle": "a01", "reason": "requested",
                          "since": "2026-12-14", "expires": None})
    _io.write_yaml(root / "no_contact.yml", nc)
    with pytest.raises(ValueError, match="no_contact"):
        log.log_message(root, lid, "out", "x", label="other", ts="2026-12-15T09:00:00Z")


def test_log_draft_of_links_to_saved_draft(root):
    lid = _sent(root)
    log.log_message(root, lid, "in", "interested", label="interested", ts="2026-12-07T09:00:00Z")
    d = reply.save_draft(root, lid, "Pro無料コード1つ #PR", ts="2026-12-07T10:00:00Z")
    out = log.log_message(root, lid, "out", "Pro無料コード1つ #PR", label="interested",
                          ts="2026-12-07T11:00:00Z", draft_of=d["ts"])
    assert out["message"]["draft_of"] == d["ts"]
    with pytest.raises(ValueError, match="không có nháp"):
        log.log_message(root, lid, "out", "x", label="other", ts="2026-12-07T12:00:00Z", draft_of="2000-01-01T00:00:00Z")


def test_save_draft_never_earlier_than_history(root):
    lid = _sent(root)
    d = reply.save_draft(root, lid, "x", ts="2020-01-01T00:00:00Z")
    assert d["ts"] >= "2026-12-06T09:00:00Z"


# --- reply: lời hứa trong hàng đợi ---
def test_reply_flags_benefit_that_contradicts_queued_promise(root):
    d = _io.load_benefits(root)
    d["benefits"].append({"benefit_id": "sampleapp-slot", "kind": "feature_slot", "app_id": "sampleapp",
                          "description": "d", "quarterly_capacity": 3, "used_this_quarter": 0, "quarter": "2026-Q4"})
    _io.save_benefits(root, d)
    lid = _sent(root)       # DM đầu đã hứa sampleapp-code-q4 (offer_code ưu tiên)
    r = reply.check_draft(root, lid, "feature slotに変更します #PR", benefit_id="sampleapp-slot", today=TODAY)
    assert not r["ok"] and any("hàng đợi" in v for v in r["violations"])


# --- report ---
def test_report_counts_closed_leads_as_sent(root, tmp_path):
    lid = _sent(root)
    log.log_message(root, lid, "in", "ok", label="other", ts="2026-12-07T09:00:00Z")
    state.apply(root, lid, "closed", "2026-12-08T09:00:00Z")
    stats = report.outreach_stats(root, "sampleapp", None, [])
    assert stats["sent"] == 1 and stats["replied"] == 1 and stats["reply_rate"] == 1.0
