from pathlib import Path
import json

import pytest

from timi_growth.analytics import snapshot as S
FIX = Path(__file__).parent / "fixtures"


def raw(app):
    return json.loads((FIX / f"baseline_{app}.json").read_text(encoding="utf-8"))


def test_normalize_baseline_sampleapp():
    snap, warnings = S.normalize(raw("sampleapp"), "sampleapp")
    assert snap["schema_version"] == 1 and snap["app_id"] == "sampleapp"
    assert snap["asc"]["impressions"] == 21 and snap["asc"]["first_time_downloads"] == 1
    assert snap["asc"]["data_through"] == "2026-12-03"
    assert len(snap["ranks"]) == 5 and all(r["rank"] is None for r in snap["ranks"])
    assert any("trễ ~2 ngày" in w for w in warnings)


def test_alias_fields_and_lag_warning():
    r = {"captured_at": "2026-12-10T00:00:00Z",
         "product_page_views": 5, "impressions": 50, "downloads": 2, "dataThrough": "2026-12-03"}
    snap, warnings = S.normalize(r, "x")
    assert snap["asc"]["page_views"] == 5 and snap["asc"]["window_days"] == 30
    assert any("trễ 7 ngày" in w for w in warnings)


def test_missing_data_through_is_estimated():
    snap, warnings = S.normalize({"impressions": 1, "page_views": 1, "downloads": 1,
                                  "captured_at": "2026-12-05T00:00:00Z"}, "x")
    assert snap["asc"]["data_through"] == "2026-12-03"
    assert any("thiếu data_through" in w for w in warnings)


def test_rejects_missing_or_negative():
    with pytest.raises(S.SnapshotError):
        S.normalize({"impressions": 1}, "x")
    with pytest.raises(S.SnapshotError):
        S.normalize({"impressions": -1, "page_views": 0, "downloads": 0}, "x")


def test_cli_writes_file(root, tmp_path, capsys):
    inp = FIX / "baseline_democam.json"
    assert S.main(["--app", "democam", "--input", str(inp), "--root", str(root)]) == 0
    out = root / "snapshots" / "2026-12-05" / "democam.json"
    assert out.exists()
    assert json.loads(out.read_text())["ranks"][0]["rank"] == 151
    assert json.loads(capsys.readouterr().out)["warnings"]


def test_cli_error_exit_code(root, tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{}")
    assert S.main(["--app", "a", "--input", str(bad), "--root", str(root)]) == 1
