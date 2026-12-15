import json

from timi_growth.analytics.snapshot import normalize, write_snapshot
from timi_growth.registry.validate import validate

from .conftest import make_lead  # noqa: F401


def _write(root, raw):
    snap, _ = normalize(raw, "sampleapp")
    write_snapshot(snap, root, day=__import__("datetime").date(2026, 12, 5))


def test_snapshot_with_zero_ratings_and_null_average_is_valid(root):
    _write(root, {"impressions": 10, "page_views": 2, "first_time_downloads": 1, "window_days": 30,
                  "data_through": "2026-12-03", "captured_at": "2026-12-05T10:00:00Z"})
    assert validate(root) == []


def test_snapshot_with_downloads_by_ct_is_valid(root):
    _write(root, {"impressions": 10, "page_views": 2, "first_time_downloads": 1, "window_days": 30,
                  "data_through": "2026-12-03", "captured_at": "2026-12-05T10:00:00Z",
                  "downloads_by_ct": {"ld-a-sampleapp": 2}})
    assert validate(root) == []


def test_past_queue_with_declined_no_contact_lead_is_valid(root):
    """Hồi quy: lead từng nằm trong hàng đợi, sau đó từ chối -> vào no_contact; file queue cũ không được báo lỗi."""
    from timi_growth.registry import store
    from .conftest import make_lead
    make_lead(root, status="declined")
    store.write_yaml(root / "no_contact.yml", {"entries": [{"lead_id": "x-a", "platform": "x", "handle": "a",
                                                           "reason": "declined", "since": "2026-12-07", "expires": None}]})
    store.write_yaml(root / "queue" / "dm_queue_2026-12-06.yml", {"items": [{
        "rank": 1, "lead_id": "x-a", "app_id": "sampleapp", "profile_url": "https://x.com/a", "handle": "a",
        "draft_text": "d", "expected_value": 1.0}]})
    assert validate(root) == []
    make_lead(root, status="queued")          # chưa liên hệ mà đã ở no_contact: vẫn là lỗi
    assert any("[no_contact]" in e for e in validate(root))
