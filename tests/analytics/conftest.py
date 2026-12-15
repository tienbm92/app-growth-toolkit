import json
import shutil
from pathlib import Path

import pytest
import yaml

FIX = Path(__file__).parent / "fixtures"

APPS = json.loads((FIX / "apps.json").read_text(encoding="utf-8"))


@pytest.fixture
def root(tmp_path):
    (tmp_path / "apps.yml").write_text(yaml.safe_dump(APPS, allow_unicode=True), encoding="utf-8")
    return tmp_path


@pytest.fixture
def baseline_root(root):
    """Portfolio có snapshot dựng từ bảng số trong BASELINE_2026-12-05.md."""
    from timi_growth.analytics.snapshot import normalize, write_snapshot

    for app in ("sampleapp", "democam", "demotimer"):
        raw = json.loads((FIX / f"baseline_{app}.json").read_text(encoding="utf-8"))
        snap, _ = normalize(raw, app)
        write_snapshot(snap, root)
    return root
