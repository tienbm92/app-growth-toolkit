import json

import yaml

from timi_growth.outreach import attribution, ingest
from timi_growth.registry.validate import validate
from timi_growth.store_growth import audit, feed

from .helpers import raw_lead


def write(root, name, data):
    (root / name).write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")


def cards(root, *cs):
    write(root, "promo_cards.yml", {"schema_version": 1, "cards": list(cs)})


C = {"id": "sampleapp-ja", "app_id": "sampleapp", "title": "t", "body": "b", "audience_tags": ["students-jp"], "locales": ["ja"]}


def test_feed_builds_valid_feed_with_ct(root):
    cards(root, C)
    f, errs = feed.build(root)
    assert errs == [] and f["cards"][0]["cta_url"] == "https://apps.apple.com/app/id6841860717?ct=xpromo"
    assert feed.main(["--root", str(root)]) == 0
    assert validate(root) == []


def test_feed_rejects_bad_cards(root):
    cards(root, {**C, "app_id": "ghost"}, {**C, "id": "b", "audience_tags": ["nope"]},
          {**C, "id": "c", "title": "x" * 61})
    assert feed.build(root)[1]
    cards(root, {**C, "app_id": "ghost"}, {**C, "id": "b", "audience_tags": ["nope"]})
    _, errs = feed.build(root)
    assert any("app_id không tồn tại" in e for e in errs) and any("audience tag" in e for e in errs)


def test_feed_rejects_not_live_app(root):
    d = yaml.safe_load((root / "apps.yml").read_text())
    d["apps"][0]["status"] = "prepare"
    write(root, "apps.yml", d)
    cards(root, C)
    assert any("chưa live" in e for e in feed.build(root)[1])


def test_validate_catches_bad_feed_file(root):
    (root / "feed").mkdir()
    (root / "feed" / "promo_feed.json").write_text(json.dumps({"schema_version": 1, "cards": [
        {"id": "x", "app_id": "sampleapp", "title": "t", "body": "b", "cta_url": "https://evil.example/x",
         "audience_tags": [], "locales": []}]}))
    assert any("[feed]" in e for e in validate(root))


def test_cpp_validate_and_attribution_link(root):
    ingest.ingest(root, "sampleapp", [raw_lead("g1")], today="2026-12-05", ts="2026-12-05T10:00:00Z")
    write(root, "cpp.yml", {"schema_version": 1, "pages": [
        {"cpp_id": "sampleapp-exam", "app_id": "sampleapp", "name": "Exam", "locale": "ja", "status": "draft"}]})
    assert validate(root) == []
    try:
        attribution.ensure(root, "x-g1", "sampleapp", cpp_id="sampleapp-exam")
        assert False, "draft CPP không được dùng"
    except ValueError as e:
        assert "chưa live" in str(e)
    write(root, "cpp.yml", {"schema_version": 1, "pages": [
        {"cpp_id": "sampleapp-exam", "app_id": "sampleapp", "name": "Exam", "locale": "ja", "status": "live",
         "ppid": "abc-123", "url": "https://apps.apple.com/app/id6841860717?ppid=abc-123"}]})
    link = attribution.ensure(root, "x-g1", "sampleapp", cpp_id="sampleapp-exam")
    assert "ppid=abc-123&ct=ld-g1-sampleapp" in link["product_page_url"] and validate(root) == []
    write(root, "cpp.yml", {"schema_version": 1, "pages": [
        {"cpp_id": "sampleapp-exam", "app_id": "ghost", "name": "E", "locale": "ja", "status": "live"}]})
    errs = validate(root)
    assert any("app_id không tồn tại" in e for e in errs) and any("[cpp]" in e for e in errs)


def test_offer_codes_validate(root):
    write(root, "offer_codes.yml", {"schema_version": 1, "offers": [
        {"app_id": "ghost", "offer_id": "o", "batches": [{"batch_id": "b", "number_of_codes": 5, "codes": ["SECRET"]}]}]})
    errs = validate(root)
    assert any("app_id không tồn tại" in e for e in errs) and any("codes" in e for e in errs)   # không cho lưu giá trị mã


def test_audit_gaps_and_kids_exempt_from_feed(root):
    res = audit.audit(root, "2026-12-05")["sampleapp"]
    assert "snapshot" in res["gaps"] and "cpp_live" in res["gaps"] and "kill_criteria_measurable" in res["gaps"]
