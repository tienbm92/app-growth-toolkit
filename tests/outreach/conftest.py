import json
import pytest
import yaml


@pytest.fixture
def root(tmp_path):
    r = tmp_path / "portfolio"
    r.mkdir()
    (r / "apps.yml").write_text(yaml.safe_dump({"schema_version": 1, "apps": [{
        "app_id": "sampleapp", "name": "SampleApp", "asc_id": "1000000001", "bundle_id": "example-studio.SampleApp",
        "status": "live", "countries": ["JP"], "languages": ["ja"], "audiences": ["students-jp", "study-accounts"],
        "seed_keywords": ["redsheet", "studysheet"], "store_url": "https://apps.apple.com/app/id6841860717"}]},
        allow_unicode=True))
    (r / "audiences.yml").write_text(yaml.safe_dump({"schema_version": 1, "audiences": [
        {"tag": "students-jp", "description": "Học sinh JP", "platforms": ["x"], "countries": ["JP"]},
        {"tag": "study-accounts", "description": "勉強垢", "platforms": ["x"], "countries": ["JP"]}]},
        allow_unicode=True))
    (r / "benefits.yml").write_text(yaml.safe_dump({"schema_version": 1, "benefits": [{
        "benefit_id": "sampleapp-code-q4", "kind": "offer_code", "app_id": "sampleapp",
        "description": "Pro 無料オファーコード", "quarterly_capacity": 2, "used_this_quarter": 0,
        "quarter": "2026-Q4"}]}, allow_unicode=True))
    (r / "no_contact.yml").write_text(yaml.safe_dump({"schema_version": 1, "entries": [{
        "lead_id": "x-blocked01", "platform": "x", "handle": "blocked01", "reason": "declined",
        "since": "2026-10-01", "expires": None}]}))
    return r


@pytest.fixture
def raw_file(tmp_path):
    def make(leads):
        p = tmp_path / "leads_raw.json"
        p.write_text(json.dumps({"leads": leads}, ensure_ascii=False))
        return p
    return make
