"""A3: đánh giá kill criteria -> giữ / sửa / dừng ở D+7/14/21 + chẩn đoán điểm nghẽn.

Tiêu chí là chuỗi tự do trong apps.yml (ví dụ "ngày 21: top 10 redsheet JP và >=3 Pro/ngày").
Parser hiểu: `ngày N`, `top N [từ khóa] [QG]`, `>=X <gì đó>/ngày`. Phần không hiểu được -> "sửa"
(yêu cầu viết lại tiêu chí đo được), không đoán.
"""
from __future__ import annotations

import re
from datetime import date

CHECKPOINTS = (7, 14, 21)
DEFAULT_TARGET_DAY = 21
# Ngưỡng chẩn đoán (đơn giản, có thể chỉnh)
MIN_IMPRESSIONS_PER_DAY = 100
MIN_PAGEVIEW_TO_DOWNLOAD = 0.20
MIN_DOWNLOAD_TO_PAID = 0.02

KEEP, FIX, STOP = "giữ", "sửa", "dừng"


def parse_criteria(text: str | None, app: dict | None = None) -> dict:
    text = text or ""
    app = app or {}
    out: dict = {"raw": text, "target_day": DEFAULT_TARGET_DAY, "rank": None, "paid_per_day": None}
    m = re.search(r"ng[àa]y\s*(\d+)", text, re.IGNORECASE)
    if m:
        out["target_day"] = int(m.group(1))
    m = re.search(r"top\s*(\d+)", text, re.IGNORECASE)
    if m:
        country = next((c for c in app.get("countries", []) if re.search(rf"\b{c}\b", text)), None)
        keyword = next((k for k in app.get("seed_keywords", []) if k in text), None)
        out["rank"] = {"top": int(m.group(1)), "country": country, "keyword": keyword}
    m = re.search(r"(?:>=|≥)\s*(\d+(?:[.,]\d+)?)[^/]*/\s*ng[àa]y", text, re.IGNORECASE)
    if m:
        out["paid_per_day"] = float(m.group(1).replace(",", "."))
    out["parsed"] = bool(out["rank"] or out["paid_per_day"])
    return out


def checkpoint_for(days_since_launch: int) -> int | None:
    done = [c for c in CHECKPOINTS if days_since_launch >= c]
    return done[-1] if done else None


def diagnose(asc: dict, days_live: int | None = None) -> dict:
    """Điểm nghẽn theo thứ tự phễu: hiển thị -> CVR trang -> thanh toán."""
    window = max(1, min(asc.get("window_days", 1), days_live or asc.get("window_days", 1)))
    impr, pv, dl = asc["impressions"], asc["page_views"], asc["first_time_downloads"]
    paid = asc.get("paid_conversions")
    metrics = {
        "impressions_per_day": round(impr / window, 2),
        "pageview_to_download": round(dl / pv, 4) if pv else None,
        "download_to_paid": round(paid / dl, 4) if (paid is not None and dl) else None,
    }
    if metrics["impressions_per_day"] < MIN_IMPRESSIONS_PER_DAY:
        bottleneck, why = "hiển thị thấp", "ít người thấy app trong tìm kiếm/Browse: sửa từ khóa, tên, phân phối"
    elif pv and metrics["pageview_to_download"] < MIN_PAGEVIEW_TO_DOWNLOAD:
        bottleneck, why = "CVR thấp", "người xem trang nhưng không tải: sửa icon, ảnh, mô tả, rating"
    elif paid is not None and dl and metrics["download_to_paid"] < MIN_DOWNLOAD_TO_PAID:
        bottleneck, why = "thanh toán thấp", "tải nhưng không mua: sửa paywall, giá, thời điểm đề nghị mua"
    else:
        bottleneck, why = "không rõ", "phễu không có điểm nghẽn rõ theo ngưỡng"
    return {"bottleneck": bottleneck, "reason": why, "metrics": metrics}


def _rank_ok(spec: dict, ranks: list[dict]) -> tuple[bool, int | None]:
    cands = [
        r for r in ranks
        if (not spec["country"] or r["country"] == spec["country"])
        and (not spec["keyword"] or r["keyword"] == spec["keyword"])
        and r.get("rank") is not None
    ]
    if not cands:
        return False, None
    best = min(r["rank"] for r in cands)
    return best <= spec["top"], best


def evaluate(app: dict, snapshot: dict | None, today: date) -> dict:
    """Trả về dict: verdict (giữ/sửa/dừng), checkpoint, reasons, next_step, diagnosis."""
    crit = parse_criteria(app.get("kill_criteria"), app)
    launch = app.get("launch_date")
    base = {"app_id": app.get("app_id"), "criteria": crit["raw"], "verdict": KEEP,
            "checkpoint": None, "days_live": None, "reasons": [], "next_step": "",
            "diagnosis": None, "checks": []}
    if launch is None:
        base.update(verdict=FIX, reasons=["thiếu launch_date trong apps.yml"],
                    next_step="Điền launch_date rồi đánh giá lại.")
        return base
    if not isinstance(launch, date):
        launch = date.fromisoformat(str(launch))
    days = (today - launch).days
    base["days_live"] = days
    cp = checkpoint_for(days)
    base["checkpoint"] = cp
    if snapshot is None:
        base.update(verdict=FIX, reasons=["chưa có snapshot số liệu"],
                    next_step="Chạy analytics.snapshot cho app này rồi đánh giá lại.")
        return base
    base["diagnosis"] = diagnose(snapshot["asc"], days)
    if cp is None:
        base["reasons"] = [f"mới D+{days}, chưa tới mốc D+7: chỉ theo dõi"]
        base["next_step"] = "Đợi tới D+7; trong lúc đó đẩy phân phối (outreach, từ khóa)."
        return base
    if not crit["parsed"]:
        base.update(verdict=FIX, reasons=["kill_criteria không đo được bằng số (không có top N hoặc >=X/ngày)"],
                    next_step="Viết lại kill_criteria dạng: 'ngày 21: top 10 <từ khóa> <QG> và >=3 <đơn vị>/ngày'.")
        return base

    checks = []
    if crit["rank"]:
        ok, best = _rank_ok(crit["rank"], snapshot.get("ranks", []))
        tgt = crit["rank"]
        checks.append({"name": f"top {tgt['top']}", "met": ok,
                       "detail": f"hạng tốt nhất {best if best else 'ngoài top 200'}"})
    if crit["paid_per_day"] is not None:
        asc = snapshot["asc"]
        paid = asc.get("paid_conversions")
        window = max(1, min(asc["window_days"], days))
        if paid is None:
            checks.append({"name": f">={crit['paid_per_day']}/ngày", "met": False,
                           "detail": "chưa có paid_conversions trong snapshot"})
        else:
            rate = paid / window
            checks.append({"name": f">={crit['paid_per_day']}/ngày", "met": rate >= crit["paid_per_day"],
                           "detail": f"{rate:.2f}/ngày ({paid} trong {window} ngày)"})
    base["checks"] = checks
    met = sum(1 for c in checks if c["met"])
    total = len(checks)
    diag = base["diagnosis"]
    target = crit["target_day"]
    detail = "; ".join(f"{c['name']}: {'đạt' if c['met'] else 'chưa'} ({c['detail']})" for c in checks)

    if met == total:
        base.update(verdict=KEEP, reasons=[f"D+{days}: đạt {met}/{total} tiêu chí. {detail}"],
                    next_step="Giữ, tiếp tục đo; cân nhắc tăng phân phối.")
    elif days >= target:
        if met == 0:
            base.update(verdict=STOP,
                        reasons=[f"D+{days} (mốc kill D+{target}): 0/{total} tiêu chí. {detail}",
                                 f"điểm nghẽn: {diag['bottleneck']} ({diag['reason']})"],
                        next_step="Dừng: ngừng đầu tư, ghi bài học vào LESSONS, chuyển công sức sang app khác.")
        else:
            base.update(verdict=FIX,
                        reasons=[f"D+{days} (mốc kill D+{target}): đạt {met}/{total} tiêu chí. {detail}",
                                 f"điểm nghẽn: {diag['bottleneck']} ({diag['reason']})"],
                        next_step=f"Sửa đúng điểm nghẽn '{diag['bottleneck']}' và đo lại sau 7 ngày; không sửa được thì dừng.")
    else:
        # Chưa tới mốc kill: D+7/D+14. Sửa nếu có điểm nghẽn rõ, nếu không giữ để đo tiếp.
        if diag["bottleneck"] != "không rõ" and met == 0:
            base.update(verdict=FIX,
                        reasons=[f"D+{days} (mốc kill D+{target}): 0/{total} tiêu chí. {detail}",
                                 f"điểm nghẽn: {diag['bottleneck']} ({diag['reason']})"],
                        next_step=f"Sửa điểm nghẽn '{diag['bottleneck']}' ngay, còn {target - days} ngày tới mốc kill.")
        else:
            base.update(verdict=KEEP, reasons=[f"D+{days}: chưa tới mốc kill D+{target}. {detail}"],
                        next_step="Giữ và đo tiếp tới mốc kill.")
    return base
