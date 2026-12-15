# Playbook: Review Ops

1. Agent xuất review ASC ra `reviews.json` ({id, rating, text, locale, app_id}).
2. `python -m timi_growth.review_ops.triage --input reviews.json` -> nhãn bug/feature/praise/rating-risk,
   nháp trả lời theo ngôn ngữ (en/ja/ko/vi, ngoài ra dùng en), backlog gộp theo chủ đề.
3. Owner đọc nháp, chỉnh, rồi tự trả lời trong ASC. Công cụ không gửi gì. Nháp không hứa ngày sửa hay tính năng.
4. Ưu tiên: bug có nhiều review nhất -> rating-risk -> feature.
