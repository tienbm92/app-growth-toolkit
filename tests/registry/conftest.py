from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
PORTFOLIO = REPO.parent / "timi-portfolio"


@pytest.fixture
def root(tmp_path):
    """Portfolio hợp lệ tối thiểu, độc lập với dữ liệu thật."""
    from timi_growth.registry.store import write_yaml

    write_yaml(tmp_path / "apps.yml", {"apps": [
        {"app_id": "sampleapp", "name": "SampleApp", "asc_id": "1", "bundle_id": "b.h", "status": "live",
         "countries": ["JP"], "languages": ["ja"], "audiences": ["students-jp"]},
        {"app_id": "demotimer", "name": "DemoTimer", "asc_id": "2", "bundle_id": "b.n", "status": "live",
         "countries": ["US"], "languages": ["en"], "audiences": ["students-jp"], "flags": ["kids"]}]})
    write_yaml(tmp_path / "audiences.yml", {"audiences": [
        {"tag": "students-jp", "description": "d", "platforms": ["x"]}]})
    write_yaml(tmp_path / "benefits.yml", {"benefits": [
        {"benefit_id": "sampleapp-code", "kind": "offer_code", "app_id": "sampleapp", "description": "d",
         "quarterly_capacity": 2, "used_this_quarter": 0, "quarter": "2026-Q4"}]})
    write_yaml(tmp_path / "no_contact.yml", {"entries": []})
    for d in ("leads", "conversations", "activity", "queue", "snapshots"):
        (tmp_path / d).mkdir()
    return tmp_path


def make_lead(root, lead_id="x-a", **over):
    from timi_growth.registry.store import write_yaml

    handle = lead_id.split("-", 1)[1]
    lead = {"lead_id": lead_id, "platform": "x", "handle": handle,
            "profile_url": f"https://x.com/{handle}", "country": "JP",
            "audience_tags": ["students-jp"], "score": 50, "apps": ["sampleapp"], "status": "new",
            "status_updated_at": "2026-12-05T10:00:00Z", "disclosure_required": True}
    lead.update(over)
    write_yaml(root / "leads" / f"{lead['lead_id']}.yml", lead)
    return lead


def conv(ts, direction="out", label="intro", draft=False, app_id="sampleapp"):
    r = {"schema_version": 1, "ts": ts, "direction": direction, "channel": "x_dm", "app_id": app_id,
         "text": "hi", "label": label, "sent_by": "owner" if direction == "out" else "lead"}
    if draft:
        r["draft"] = True
    return r
