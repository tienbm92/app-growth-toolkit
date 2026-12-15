from pathlib import Path
import json
from datetime import date

from timi_growth.analytics.kill import evaluate, parse_criteria, checkpoint_for, diagnose
APPS = json.loads((Path(__file__).parent / "fixtures" / "apps.json").read_text(encoding="utf-8"))

HIDEMO = APPS["apps"][0]
D21 = date(2026, 12, 23)  # launch 2026-12-02 + 21


def snap(rank=None, paid=0, impressions=3000, pv=300, dl=100, window=21):
    return {"asc": {"impressions": impressions, "page_views": pv, "first_time_downloads": dl,
                    "paid_conversions": paid, "window_days": window, "data_through": "2026-12-21"},
            "ranks": [{"country": "JP", "keyword": "redsheet", "rank": rank, "top_ratings": []}]}


def test_parse_criteria():
    c = parse_criteria(HIDEMO["kill_criteria"], HIDEMO)
    assert c["target_day"] == 21
    assert c["rank"] == {"top": 10, "country": "JP", "keyword": "redsheet"}
    assert c["paid_per_day"] == 3


def test_checkpoints():
    assert checkpoint_for(3) is None
    assert checkpoint_for(7) == 7 and checkpoint_for(20) == 14 and checkpoint_for(30) == 21


def test_keep_all_met():
    r = evaluate(HIDEMO, snap(rank=5, paid=84), D21)  # 84/21 = 4/ngày
    assert r["verdict"] == "giữ" and r["checkpoint"] == 21


def test_fix_partial_met():
    r = evaluate(HIDEMO, snap(rank=8, paid=10, impressions=30000, pv=3000, dl=1000), D21)
    assert r["verdict"] == "sửa"
    assert r["diagnosis"]["bottleneck"] == "thanh toán thấp"
    assert r["next_step"]


def test_stop_none_met_at_kill_day():
    r = evaluate(HIDEMO, snap(rank=None, paid=0, impressions=100, pv=5, dl=1), D21)
    assert r["verdict"] == "dừng"
    assert r["diagnosis"]["bottleneck"] == "hiển thị thấp"
    assert r["next_step"]


def test_early_checkpoint_fix_with_bottleneck_and_keep_if_unclear():
    d14 = date(2026, 12, 16)
    r = evaluate(HIDEMO, snap(rank=None, paid=0, impressions=100, pv=5, dl=1, window=14), d14)
    assert r["checkpoint"] == 14 and r["verdict"] == "sửa"


def test_before_first_checkpoint_only_monitor():
    r = evaluate(HIDEMO, snap(), date(2026, 12, 5))
    assert r["verdict"] == "giữ" and r["checkpoint"] is None and r["days_live"] == 3


def test_unparseable_criteria_asks_to_rewrite():
    app = {**HIDEMO, "kill_criteria": "xem sau"}
    r = evaluate(app, snap(), D21)
    assert r["verdict"] == "sửa" and "kill_criteria" in r["reasons"][0]


def test_diagnosis_cvr_low():
    d = diagnose({"impressions": 6000, "page_views": 1000, "first_time_downloads": 50,
                  "paid_conversions": 5, "window_days": 30})
    assert d["bottleneck"] == "CVR thấp"
