# Playbook: Analytics (snapshot, báo cáo tuần, kill criteria)

1. Agent lấy số ASC (MCP `appstore-connect`) + thứ hạng (iTunes Search) và ghi `asc_<app>.json`
   (`impressions`, `page_views`, `first_time_downloads`, tùy chọn `paid_conversions`, `window_days`,
   `data_through`, `downloads_by_ct`, `ranks`, `rating`).
2. `python -m timi_growth.analytics.snapshot --app <id> --input asc_<app>.json` -> `snapshots/<date>/<app>.json`.
   Số ASC trễ ~2 ngày: luôn đọc `data_through`, không coi là số hôm nay.
3. `python -m timi_growth.analytics.report --week <ngày cuối tuần>` -> `reports/week_<date>.md`:
   phễu theo app, đổi so tuần trước, outreach (trạng thái, tỷ lệ trả lời/đăng, tải theo `ct`), lợi ích/lượt tải, kill criteria.
4. Kill criteria dạng đo được: `ngày 21: top 10 <từ khóa> <QG> và >=3 <đơn vị>/ngày`. Mốc D+7/14/21.
   - Đạt hết: giữ. Đạt một phần ở/sau mốc kill: sửa đúng điểm nghẽn. Không đạt gì tại mốc kill: dừng.
   - Điểm nghẽn theo phễu: hiển thị thấp -> CVR thấp -> thanh toán thấp.
5. Owner quyết định cuối cùng; công cụ chỉ đề xuất.
