# Lệnh CLI (khớp CONTRACT mục 3)
Chạy trong `timi-grow/timi-growth`. Tiền tố: `uv run python -m`.

- `timi_growth.registry.validate [--root DIR]`
- `timi_growth.outreach.ingest --app A --raw leads_raw.json`
- `timi_growth.outreach.queue --date D [--limit N]`
- `timi_growth.outreach.log --lead L --in/--out --text T [--label X]`
- `timi_growth.outreach.reply --lead L`
- `timi_growth.outreach.monitor --today D`
- `timi_growth.outreach.activity --lead L --url U [--window 24h|3d|7d --views N --likes N --comments N --shares N --disclosure-ok true|false] [--ts T]`
- `timi_growth.outreach.state --lead L --to STATUS [--commitment JSON]`
- `timi_growth.outreach.attribution --lead L --app A`
- `timi_growth.outreach.profile --lead L [--today D] [--format json|md]` — hồ sơ 360° một lead (chỉ đọc), có `next_actions`
- `timi_growth.outreach.ledger [--app A] [--benefit B] [--quarter Q] [--today D] [--format json|md]` — sổ cái benefit/offer code/CPP/ct theo lead + cảnh báo (chỉ đọc)
- `timi_growth.outreach.recontact --today D [--app A] [--format json|md]` — người đủ điều kiện liên hệ lại ở quý này (chỉ đọc)
- `timi_growth.analytics.snapshot --app A --input asc.json`
- `timi_growth.analytics.report --week D`
- `timi_growth.review_ops.triage --input reviews.json` (không có `--root`)
- `timi_growth.store_growth.feed [--check]` — sinh/kiểm `feed/promo_feed.json` từ `promo_cards.yml`
- `timi_growth.store_growth.audit [--app A] [--today D]` — mục Store Growth còn thiếu mỗi app
- Cờ thêm: `outreach.log --draft-of <ts nháp>`, `outreach.reply --template thanks|price|benefit|later|decline|interested [--ts T]`, `outreach.attribution --cpp <cpp_id> [--offer-code C]`

Cờ chung của CLI outreach: `--root DIR`, `--today D`, `--ts T`. Cờ đã chốt trong CONTRACT v1.1; nếu `--help` của module thật lệch thì sửa CONTRACT trước.

## Nhãn hội thoại hợp lệ
intro, interested, question_price, question_benefit, decline, silent, thanks, reminder, other.
## Vòng đời lead
new → queued → sent → (replied | no_reply) → negotiating → agreed → awaiting_post → posted → measured → closed; mọi trạng thái có thể → declined/closed.
## Lịch gợi ý
- Hằng ngày 07:30 (giờ VN): S1 snapshot mọi app `live`/`review`, rồi S7 `outreach.monitor --today <hôm nay>`.
- Thứ Hai: S9 `analytics.report --week <ngày thứ Hai>`.
- Theo yêu cầu: S3-S5, S6c, review.
