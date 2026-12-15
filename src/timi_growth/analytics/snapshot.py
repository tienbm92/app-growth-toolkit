"""A1: chuẩn hóa JSON ASC thô -> snapshots/<date>/<app_id>.json (CONTRACT §2).

Đầu vào thô do agent ghi ra (không gọi mạng). Chấp nhận vài tên trường khác nhau.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

from .common import parse_date, portfolio_root

LAG_WARN_DAYS = 2  # dữ liệu ASC trễ ~2 ngày là bình thường; hơn nữa mới cảnh báo "cũ"

_ALIASES = {
    "impressions": ("impressions", "impressionsTotal"),
    "page_views": ("page_views", "product_page_views", "pageViews", "productPageViews"),
    "first_time_downloads": ("first_time_downloads", "downloads", "firstTimeDownloads"),
    "sessions": ("sessions",),
    "paid_conversions": ("paid_conversions", "paid", "paidConversions"),
    "window_days": ("window_days", "windowDays"),
    "data_through": ("data_through", "dataThrough"),
    "downloads_by_ct": ("downloads_by_ct",),
}


class SnapshotError(ValueError):
    pass


def _pick(src: dict, key: str):
    for name in _ALIASES[key]:
        if name in src and src[name] is not None:
            return src[name]
    return None


def _num(value, field: str):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SnapshotError(f"{field} phải là số, nhận {value!r}")
    if value < 0:
        raise SnapshotError(f"{field} không được âm")
    return value


def normalize(raw: dict, app_id: str, now: datetime | None = None) -> tuple[dict, list[str]]:
    """Trả về (snapshot, warnings)."""
    now = now or datetime.now(timezone.utc)
    asc_src = raw.get("asc", raw)
    warnings: list[str] = []

    asc: dict = {}
    for key in ("impressions", "page_views", "first_time_downloads"):
        val = _pick(asc_src, key)
        if val is None:
            raise SnapshotError(f"thiếu {key} trong dữ liệu ASC thô")
        asc[key] = _num(val, key)
    for key in ("sessions", "paid_conversions"):
        val = _pick(asc_src, key)
        if val is not None:
            asc[key] = _num(val, key)
    wd = _pick(asc_src, "window_days")
    asc["window_days"] = int(_num(wd if wd is not None else 30, "window_days"))
    if asc["page_views"] > asc["impressions"]:
        warnings.append("page_views > impressions: kiểm tra lại dữ liệu thô")
    if asc["first_time_downloads"] > asc["page_views"] and asc["page_views"] > 0:
        warnings.append("downloads > page_views: có thể do tải từ nguồn không qua trang sản phẩm")
    by_ct = _pick(asc_src, "downloads_by_ct")
    if by_ct:
        asc["downloads_by_ct"] = {str(k): int(v) for k, v in by_ct.items()}

    captured_raw = raw.get("captured_at")
    captured = (
        datetime.fromisoformat(captured_raw.replace("Z", "+00:00")) if captured_raw else now
    )
    captured_at = captured.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    dt = _pick(asc_src, "data_through")
    if dt is None:
        warnings.append("thiếu data_through: coi như dữ liệu trễ ~2 ngày (ước tính)")
        dt = (captured.date().fromordinal(captured.date().toordinal() - LAG_WARN_DAYS)).isoformat()
    else:
        dt = parse_date(str(dt)).isoformat()
    asc["data_through"] = dt
    lag = (captured.date() - parse_date(dt)).days
    if lag > LAG_WARN_DAYS:
        warnings.append(
            f"dữ liệu ASC trễ {lag} ngày (data_through={dt}); mức bình thường ~{LAG_WARN_DAYS} ngày"
        )
    else:
        warnings.append(
            f"lưu ý: ASC trễ ~{LAG_WARN_DAYS} ngày, số liệu chỉ tới {dt}, chưa phản ánh hôm nay"
        )

    ranks = []
    for r in raw.get("ranks", []) or []:
        if "country" not in r or "keyword" not in r:
            raise SnapshotError("mỗi rank cần country và keyword")
        rank = r.get("rank")
        if rank is not None:
            rank = int(rank)
        ranks.append(
            {
                "country": r["country"],
                "keyword": r["keyword"],
                "rank": rank,
                "top_ratings": list(r.get("top_ratings", [])),
            }
        )
    rating_src = raw.get("rating") or {"count": 0, "average": None}
    rating = {"count": int(rating_src.get("count", 0)), "average": rating_src.get("average")}

    snap = {
        "schema_version": 1,
        "app_id": app_id,
        "captured_at": captured_at,
        "asc": asc,
        "ranks": ranks,
        "rating": rating,
    }
    return snap, warnings


def write_snapshot(snap: dict, root: Path, day: date | None = None) -> Path:
    day = day or parse_date(snap["captured_at"])
    out = root / "snapshots" / day.isoformat() / f"{snap['app_id']}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(snap, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="timi_growth.analytics.snapshot")
    ap.add_argument("--app", required=True)
    ap.add_argument("--input", required=True)
    ap.add_argument("--root")
    ap.add_argument("--date", help="ghi đè ngày thư mục snapshot (YYYY-MM-DD)")
    args = ap.parse_args(argv)
    try:
        raw = json.loads(Path(args.input).read_text(encoding="utf-8"))
        snap, warnings = normalize(raw, args.app)
        out = write_snapshot(
            snap, portfolio_root(args.root), parse_date(args.date) if args.date else None
        )
    except (OSError, ValueError) as e:  # SnapshotError, JSON, ngày sai
        print(json.dumps({"error": str(e)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps({"path": str(out), "warnings": warnings}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
