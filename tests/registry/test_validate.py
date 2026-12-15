import json
import subprocess
import sys

import pytest
import yaml

from timi_growth.registry import store
from timi_growth.registry.validate import validate

from .conftest import PORTFOLIO, REPO, conv, make_lead


def has(errs, *needles):
    return any(all(n in e for n in needles) for e in errs)


def test_valid_minimal_portfolio(root):
    make_lead(root)
    store.write_jsonl(root / "conversations" / "x-a.jsonl", [conv("2026-12-05T10:00:00Z")])
    assert validate(root) == []


@pytest.mark.skipif(not PORTFOLIO.exists(), reason="requires the private portfolio data repo")
def test_real_portfolio_valid():
    assert validate(PORTFOLIO) == []


def test_cli_exit_codes(root):
    cmd = [sys.executable, "-m", "timi_growth.registry.validate", "--root", str(root)]
    env = {"PYTHONPATH": str(REPO / "src")}
    ok = subprocess.run(cmd, capture_output=True, text=True, env=env)
    assert ok.returncode == 0 and json.loads(ok.stdout)["ok"] is True
    (root / "apps.yml").write_text("schema_version: 1\napps: [{app_id: BAD}]\n")
    bad = subprocess.run(cmd, capture_output=True, text=True, env=env)
    assert bad.returncode == 1 and json.loads(bad.stdout)["error_count"] > 0


def test_missing_required_file(root):
    (root / "benefits.yml").unlink()
    assert has(validate(root), "benefits.yml", "[missing]")


def test_schema_violation_bad_status_and_missing_field(root):
    make_lead(root, status="flying")
    assert has(validate(root), "leads/x-a.yml", "[schema]", "status")
    d = yaml.safe_load((root / "leads" / "x-a.yml").read_text())
    del d["profile_url"]
    (root / "leads" / "x-a.yml").write_text(yaml.dump(d))
    assert has(validate(root), "profile_url")


def test_schema_version_must_be_1(root):
    d = yaml.safe_load((root / "apps.yml").read_text())
    d["schema_version"] = 2
    (root / "apps.yml").write_text(yaml.dump(d))
    assert has(validate(root), "apps.yml", "[schema]")


def test_yaml_parse_error(root):
    (root / "audiences.yml").write_text("a: [unclosed\n")
    assert has(validate(root), "audiences.yml", "[parse]")


def test_lead_id_mismatch_filename_and_duplicate_person(root):
    make_lead(root, "x-a")
    store.write_yaml(root / "leads" / "x-b.yml", store.read_yaml(root / "leads" / "x-a.yml"))
    errs = validate(root)
    assert has(errs, "[duplicate]", "x-b")
    assert has(errs, "cùng người")


def test_duplicate_person_different_ids(root):
    make_lead(root, "x-a")
    make_lead(root, "x-a2", handle="A")
    assert has(validate(root), "cùng người")


def test_unknown_app_id_in_lead(root):
    make_lead(root, apps=["ghost"])
    assert has(validate(root), "leads/x-a.yml", "[ref]", "ghost")


def test_unknown_app_in_benefit_and_audience_ref(root):
    b = store.read_yaml(root / "benefits.yml")
    b["benefits"][0]["app_id"] = "ghost"
    store.write_yaml(root / "benefits.yml", b)
    make_lead(root, audience_tags=["nope"])
    errs = validate(root)
    assert has(errs, "benefits.yml", "ghost") and has(errs, "audience tag không tồn tại")


def test_benefit_used_over_capacity(root):
    b = store.read_yaml(root / "benefits.yml")
    b["benefits"][0]["used_this_quarter"] = 3
    store.write_yaml(root / "benefits.yml", b)
    assert has(validate(root), "[capacity]", "vượt sức chứa")


def test_benefit_overcommitted_by_leads(root):
    for i in range(3):
        make_lead(root, f"x-p{i}", status="agreed",
                  commitment={"platform": "x", "kind": "post", "due_date": "2026-12-20",
                              "benefit_id": "sampleapp-code", "app_id": "sampleapp"})
    assert has(validate(root), "[capacity]", "3 lead cam kết")


def test_lead_in_no_contact(root):
    make_lead(root, status="queued")
    store.write_yaml(root / "no_contact.yml", {"entries": [
        {"lead_id": "x-a", "platform": "x", "handle": "a", "reason": "declined", "since": "2026-12-01"}]})
    assert has(validate(root), "[no_contact]", "x-a")


def test_queue_item_in_no_contact_and_limit(root):
    make_lead(root)
    store.write_yaml(root / "no_contact.yml", {"entries": [
        {"lead_id": "x-a", "platform": "x", "handle": "a", "reason": "spam", "since": "2026-12-01"}]})
    item = {"rank": 1, "lead_id": "x-a", "app_id": "sampleapp", "profile_url": "u", "handle": "a",
            "draft_text": "t", "expected_value": 1}
    store.write_yaml(root / "queue" / "dm_queue_2026-12-06.yml",
                     {"date": "2026-12-06", "daily_dm_limit": 1, "items": [item, {**item, "rank": 2}]})
    errs = validate(root)
    assert has(errs, "[no_contact]", "dm_queue") and has(errs, "[limit]")


def test_contacted_twice_same_quarter_without_reply(root):
    make_lead(root)
    store.write_jsonl(root / "conversations" / "x-a.jsonl", [
        conv("2026-10-05T10:00:00Z"), conv("2026-12-20T10:00:00Z", app_id="demotimer")])
    assert has(validate(root), "[quarter]", "2026-Q4")


def test_second_contact_ok_after_reply_other_quarter_or_draft(root):
    make_lead(root)
    store.write_jsonl(root / "conversations" / "x-a.jsonl", [
        conv("2026-10-05T10:00:00Z"), conv("2026-10-06T10:00:00Z", "in", "interested"),
        conv("2026-10-07T10:00:00Z")])
    assert not has(validate(root), "[quarter]")
    store.write_jsonl(root / "conversations" / "x-a.jsonl", [
        conv("2026-09-30T10:00:00Z"), conv("2026-10-01T10:00:00Z"),
        conv("2026-10-02T10:00:00Z", draft=True)])
    assert not has(validate(root), "[quarter]")


def test_conversation_orphan_and_bad_line(root):
    store.write_jsonl(root / "conversations" / "x-ghost.jsonl", [conv("2026-12-05T10:00:00Z")])
    make_lead(root)
    store.write_jsonl(root / "conversations" / "x-a.jsonl", [{**conv("2026-12-05T10:00:00Z"), "direction": "sideways"}])
    errs = validate(root)
    assert has(errs, "x-ghost.jsonl", "không có lead") and has(errs, "x-a.jsonl:1", "[schema]")


def test_attribution_checks(root):
    make_lead(root)
    link = {"lead_id": "x-a", "app_id": "sampleapp", "ct_param": "ld-a-sampleapp", "created_at": "2026-12-05T10:00:00Z"}
    store.write_yaml(root / "attribution.yml", {"links": [link, {**link, "lead_id": "x-zz", "app_id": "ghost"}]})
    errs = validate(root)
    assert has(errs, "x-zz") and has(errs, "ghost") and has(errs, "ct_param trùng")


def test_snapshot_schema(root):
    d = root / "snapshots" / "2026-12-05"
    d.mkdir()
    (d / "sampleapp.json").write_text(json.dumps({"schema_version": 1, "app_id": "sampleapp",
        "captured_at": "2026-12-05T10:00:00Z",
        "asc": {"impressions": -1, "page_views": 0, "first_time_downloads": 0, "window_days": 30, "data_through": "2026-12-03"}}))
    assert has(validate(root), "snapshots/2026-12-05/sampleapp.json", "[schema]")


def test_activity_bad_metric_window(root):
    make_lead(root)
    row = {"schema_version": 1, "ts": "2026-12-06T09:00:00Z", "kind": "post", "platform": "x", "url": "u",
           "detected_by": "lead_link", "metrics": [{"captured_at": "2026-12-07T09:00:00Z", "window": "99d", "source": "chrome_read"}]}
    store.write_jsonl(root / "activity" / "x-a.jsonl", [row])
    assert has(validate(root), "activity/x-a.jsonl:1", "window")


def test_templates_are_valid_against_schemas():
    from jsonschema import Draft202012Validator

    T = REPO / "templates"
    S = store.load_schema
    pairs = [("lead", store.read_yaml(T / "lead.yml")),
             ("attribution", store.read_yaml(T / "attribution.yml")),
             ("queue", store.read_yaml(T / "dm_queue.yml")),
             ("snapshot", json.loads((T / "snapshot.json").read_text()))]
    for name, data in pairs:
        assert list(Draft202012Validator(S(name)).iter_errors(data)) == [], name
    for name, f in (("conversation_line", "conversation_line.jsonl"), ("activity_line", "activity_line.jsonl")):
        for row in store.read_jsonl(T / f):
            assert list(Draft202012Validator(S(name)).iter_errors(row)) == [], name


def test_all_schemas_are_valid_draft_2020_12():
    from jsonschema import Draft202012Validator

    for n in ["apps", "audiences", "benefits", "no_contact", "lead", "conversation_line",
              "activity_line", "attribution", "queue", "snapshot"]:
        Draft202012Validator.check_schema(store.load_schema(n))
