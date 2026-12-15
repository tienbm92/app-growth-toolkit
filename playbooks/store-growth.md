# Store Growth Toolkit — gom tham chiếu ASO, ảnh store, header, Custom Product Page
Chỉ tham chiếu đường dẫn (gốc `~/Tienbm92/IOS-APP`, skill ở `~/.claude/skills`). Không sao chép bí mật; khoá ASC chỉ nằm ở máy owner, truyền qua tham số/biến môi trường.

## Tài liệu quy trình
- Go-live ASC đầy đủ: `~/.claude/skills/ios-asc-golive/SKILL.md` (bundle ID, app record, metadata API, IAP, ảnh, build, submit, gotcha).
- Mẫu checklist/plan: `sampleapp/docs/release/golive-checklist.md`, `golive-plan.md`.
- Review guideline: `sampleapp/docs/release/app-review-checklist.md`.

## ASO (metadata)
- Mẫu metadata + logic từ khoá: `sampleapp/docs/release/aso-metadata.md` (giới hạn ký tự: tên/subtitle 30, keywords 100, promo 170, description 4000).
- Kiểm giới hạn: `sampleapp/scripts/validate_metadata.py`.
- Layout fastlane deliver: `fastlane/metadata/<locale>/*.txt` trong repo từng app (`fastlane-hub` KHÔNG có trên máy tại 2026-12-05; metadata nằm trong repo app).
- Skill phân tích: `aso-market-analyzer`, notebook Indie ASO Brain (`dc7c5110`).

## Ảnh store
- Upload ảnh (6.9" iPhone, iPad 13"): `~/.claude/skills/ios-asc-golive/scripts/asc_upload_screenshots.mjs <appId> <dir> [locales]` (bản sao ở `sampleapp/scripts/`).
- Ảnh review IAP: `~/.claude/skills/ios-asc-golive/scripts/asc_iap_review_screenshot.mjs`.
- Kế hoạch và ghép ảnh: `sampleapp/docs/release/screenshot-plan.md`, `sampleapp/docs/release/screenshots/compose.py`. Chỉ thêm chữ khi UI không tự giải thích.

## Header và Search Results
- Banner 3840x1646 (Product Page Header) và 5244x2950 (Search Results). Mẫu sinh ảnh: `sampleapp/docs/release/header/make_header.py` (Pillow); ảnh mẫu cùng thư mục.
- Quy trình trong ASC: Asset Library → "+" → Upload Creative Assets → "Add for Review" + Submit (<=48h) TRƯỚC khi gán ở version page. Chi tiết: mục "Header & Search Results" của skill `ios-asc-golive`. App sau SampleApp phải làm đủ mục này.

## Custom Product Page (CPP)
- Dùng để đo CVR theo nguồn: mỗi CPP có URL `pt=` riêng; ghép với `ct=` của lead (`attribution.yml`: `product_page_url`). Tạo CPP là việc owner trong ASC; agent soạn nội dung và ghi URL vào attribution.
- Sổ CPP: `timi-portfolio/cpp.yml` (owner điền `ppid` + `url` sau khi tạo trong ASC, đổi `status: live`); `registry.validate` kiểm. Gắn cho lead: `outreach.attribution --lead L --app A --cpp <cpp_id>` ra `?ppid=...&ct=...`.
- Đo CVR trước/sau bằng `analytics.snapshot` rồi `analytics.report`; kiểm mức sẵn sàng mỗi app: `store_growth.audit`.

## Feed promo chéo (TimiKit)
Soạn thẻ trong `promo_cards.yml`, chạy `store_growth.feed` ra `feed/promo_feed.json` (host tĩnh do owner chọn). App cờ `kids` (DemoTimer) không dùng feed.

## Quy tắc
Đổi metadata/ảnh cần owner duyệt; mọi thay đổi ghi vào plan của app; đo trước/sau ít nhất 7 ngày mới kết luận.
