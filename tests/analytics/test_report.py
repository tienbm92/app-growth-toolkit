import json

import yaml

from timi_growth.analytics import report as R
from timi_growth.analytics.common import parse_date


def test_report_on_baseline(baseline_root):
    md, data = R.build_report(baseline_root, parse_date("2026-12-05"))
    assert "# Báo cáo tuần 2026-11-29 → 2026-12-05" in md
    assert "## SampleApp" in md and "| Impressions | 21 |" in md
    assert data["apps"]["democam"]["funnel"]["impressions"] == 110
    assert data["apps"]["demotimer"]["kill"]["verdict"] == "giữ"  # D+3, chưa tới mốc D+7
    assert data["apps"]["sampleapp"]["kill"]["checkpoint"] is None  # D+3
    assert "chưa có lead" in md


def test_week_over_week_delta(baseline_root):
    from timi_growth.analytics.snapshot import normalize, write_snapshot
    prev, _ = normalize({"captured_at": "2026-11-28T10:00:00Z", "impressions": 10,
                         "page_views": 1, "downloads": 0, "data_through": "2026-11-26"}, "sampleapp")
    write_snapshot(prev, baseline_root)
    md, _ = R.build_report(baseline_root, parse_date("2026-12-05"))
    assert "| Impressions | 21 | +11 |" in md


def test_outreach_section(baseline_root):
    r = baseline_root
    (r / "leads").mkdir()
    (r / "conversations").mkdir()
    (r / "activity").mkdir()
    def lead(i, status):
        (r / "leads" / f"x-a{i}.yml").write_text(yaml.safe_dump(
            {"lead_id": f"x-a{i}", "apps": ["sampleapp"], "status": status}), encoding="utf-8")
    lead(1, "posted"); lead(2, "no_reply"); lead(3, "sent"); lead(4, "declined")
    (r / "conversations" / "x-a1.jsonl").write_text(json.dumps({"direction": "in"}) + "\n")
    (r / "activity" / "x-a1.jsonl").write_text(json.dumps({"kind": "post"}) + "\n")
    (r / "attribution.yml").write_text(yaml.safe_dump({"links": [
        {"lead_id": "x-a1", "app_id": "sampleapp", "ct_param": "ld-a1-sampleapp"}]}))
    (r / "benefits.yml").write_text(yaml.safe_dump({"benefits": [
        {"app_id": "sampleapp", "used_this_quarter": 2}]}))
    snap_path = r / "snapshots" / "2026-12-05" / "sampleapp.json"
    d = json.loads(snap_path.read_text())
    d["asc"]["downloads_by_ct"] = {"ld-a1-sampleapp": 4}
    snap_path.write_text(json.dumps(d))
    _, data = R.build_report(r, parse_date("2026-12-05"))
    o = data["apps"]["sampleapp"]["outreach"]
    assert o["leads_total"] == 4 and o["sent"] == 3
    assert o["replied"] == 1 and abs(o["reply_rate"] - 1 / 3) < 1e-9
    assert o["posted"] == 1 and o["post_rate"] == 1.0
    assert o["downloads_by_lead"] == {"x-a1": 4}
    assert o["benefit_per_download"] == 0.5


def test_cli_writes_report(baseline_root, capsys):
    assert R.main(["--week", "2026-12-05", "--root", str(baseline_root)]) == 0
    assert (baseline_root / "reports" / "week_2026-12-05.md").exists()
    assert "verdicts" in json.loads(capsys.readouterr().out)


def test_cli_bad_date(baseline_root):
    assert R.main(["--week", "nope", "--root", str(baseline_root)]) == 1
