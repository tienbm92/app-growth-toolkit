# CONTRACT — hợp đồng dữ liệu và giao diện (v1)

Mọi sản phẩm nói chuyện với nhau **chỉ qua file + CLI trong tài liệu này**. Đổi hợp đồng = sửa file này trước, ghi vào `CHANGELOG` cuối file.

## 0. Quy ước chung
- Dữ liệu ở repo `timi-portfolio` (thư mục gốc = biến môi trường `TIMI_PORTFOLIO_DIR`, mặc định `../timi-portfolio` so với `timi-growth`).
- Mọi file dữ liệu có `schema_version: 1`. Thời gian ISO-8601 UTC (`2026-12-05T10:00:00Z`), ngày `YYYY-MM-DD`.
- `lead_id` = `<platform>-<handle chữ thường>` (ví dụ `x-studyaccount01`). `app_id` = slug chữ thường (`sampleapp`, `democam`, `demotimer`).
- Python 3.11, package `timi_growth` (`src/timi_growth/`), chạy bằng `uv run python -m timi_growth.<module>`. Chỉ dùng `pyyaml`, `jsonschema`, thư viện chuẩn. Không gọi mạng trong code; dữ liệu ngoài (ASC, trang social) vào qua file JSON do agent/MCP/Chrome ghi ra.
- Không tự gửi tin, không tự đăng, không đăng nhập thay người. Mọi bước "gửi" là việc của owner.
- Không ghi bí mật (khóa API, mật khẩu, token) vào bất kỳ file nào.
- Test: pytest, không phụ thuộc mạng. Mỗi module có test đi kèm.

## 1. Bố cục `timi-portfolio`
```
apps.yml                       # danh sách app
audiences.yml                  # tag audience chuẩn
benefits.yml                   # lợi ích + sức chứa theo quý
no_contact.yml                 # danh sách không liên hệ (toàn portfolio)
leads/<lead_id>.yml            # hồ sơ lead
conversations/<lead_id>.jsonl  # lịch sử hội thoại (mỗi dòng 1 tin)
activity/<lead_id>.jsonl       # bài đăng / hoạt động social + số đo theo mốc
attribution.yml                # nối ct= / Offer Code với lead
queue/dm_queue_<YYYY-MM-DD>.yml   # hàng đợi DM đã xếp ưu tiên
snapshots/<YYYY-MM-DD>/<app_id>.json   # số liệu ASC + thứ hạng
reports/                       # báo cáo tuần, baseline
```

## 2. Schema tối thiểu (trường bắt buộc đánh dấu *)

### apps.yml
```yaml
schema_version: 1
apps:
  - app_id*: sampleapp
    name*: SampleApp
    asc_id*: "1000000001"
    bundle_id*: example-studio.SampleApp
    status*: live | review | prepare
    countries*: [JP]
    languages*: [ja]
    price_model: "Free + Pro mua đứt"
    audiences*: [students-jp, study-accounts]     # tag trong audiences.yml
    seed_keywords: ["redsheet", "studysheet"]
    store_url: "https://apps.apple.com/app/id6841860717"
    kill_criteria: "ngày 21: top 10 redsheet JP và >=3 Pro/ngày"
    flags: []                                      # ví dụ [kids]
    launch_date: 2026-12-02
```

### audiences.yml
`audiences: [{tag*, description*, platforms*: [x, instagram, tiktok, youtube, blog], countries: [..]}]`

### benefits.yml
`benefits: [{benefit_id*, kind*: offer_code | feature_slot | shoutout, app_id*, description*, quarterly_capacity*, used_this_quarter*, quarter*: "2026-Q4"}]`

### no_contact.yml
`entries: [{lead_id*, platform*, handle*, reason*: declined | spam | requested | other, since*: date, expires: date|null}]`
Quy tắc: một người chỉ được liên hệ **một lần trong một quý** (kể cả khác app), trừ khi họ đã trả lời.

### leads/<lead_id>.yml
```yaml
schema_version: 1
lead_id*: x-studyaccount01
platform*: x | instagram | tiktok | youtube | blog
handle*: studyaccount01
profile_url*: https://x.com/studyaccount01
country*: JP
audience_tags*: [students-jp]
followers: 4200
score*: 0..100
score_reasons: ["post gần đây về redsheet", "followers 1k-10k"]
apps*: [sampleapp]                     # app đang nhắm tới cho lead này
status*: new | queued | sent | replied | negotiating | agreed | awaiting_post | posted | measured | closed | declined | no_reply
status_updated_at*: <ts>
last_contacted_at: <ts>|null
next_check: <date>|null             # ngày kiểm tra/follow-up kế tiếp
commitment: {platform, kind, due_date, benefit_id, app_id}|null
attribution: {ct_param, offer_code}|null     # mỗi lead một cặp riêng
disclosure_required: true
notes: ""
```
Chuyển trạng thái hợp lệ: new→queued→sent→(replied|no_reply)→negotiating→agreed→awaiting_post→posted→measured→closed; từ bất kỳ trạng thái nào có thể →declined/closed. Máy trạng thái nằm trong `timi_growth/outreach/state.py`; trạng thái sai bị từ chối.

### conversations/<lead_id>.jsonl (mỗi dòng)
```json
{"schema_version":1,"ts":"2026-12-05T10:00:00Z","direction":"out|in","channel":"x_dm|ig_dm|email|comment","app_id":"sampleapp","text":"...","label":"intro|interested|question_price|question_benefit|decline|silent|thanks|reminder|other","source_url":null,"draft_of":null,"sent_by":"owner|lead"}
```
Bản nháp trả lời (chưa gửi) là dòng có `"direction":"out","draft":true`; khi owner gửi, ghi dòng mới `draft:false` với `draft_of` trỏ về ts của nháp.

### activity/<lead_id>.jsonl (mỗi dòng)
```json
{"schema_version":1,"ts":"...","kind":"post|story|reply|repost|comment|mention","platform":"x","url":"...","detected_by":"lead_link|chrome_read|search","disclosure_ok":true,"evidence_path":null,"metrics":[{"captured_at":"...","window":"24h|3d|7d","views":0,"likes":0,"comments":0,"shares":0,"source":"lead_screenshot|chrome_read"}]}
```
Số liệu bài đăng là tùy chọn; lấy từ ảnh lead gửi hoặc agent đọc qua Chrome.

### attribution.yml
`links: [{lead_id*, app_id*, ct_param*, offer_code, product_page_url, created_at*}]`. `ct_param` dạng `ld-<lead_id rút gọn>-<app_id>`; không chứa thông tin cá nhân ngoài handle công khai.

### queue/dm_queue_<date>.yml
`items: [{rank*, lead_id*, app_id*, profile_url*, handle*, draft_text*, benefit_id, expected_value*}]`. Giới hạn mặc định `daily_dm_limit: 20` (cấu hình trong `outreach/config.py`).

### snapshots/<date>/<app_id>.json
`{schema_version, app_id, captured_at, asc: {impressions, page_views, first_time_downloads, sessions?, paid_conversions?, window_days, data_through}, ranks: [{country, keyword, rank|null, top_ratings: [..]}], rating: {count, average}}`

## 3. CLI (mỗi cái in JSON hoặc YAML ra stdout, mã thoát ≠ 0 khi lỗi)
| Lệnh | Việc |
|---|---|
| `python -m timi_growth.registry.validate [--root DIR]` | Kiểm tất cả file dữ liệu theo schema + quy tắc chéo (trùng lead_id, app_id không tồn tại, benefit vượt sức chứa, lead trong no_contact) |
| `python -m timi_growth.outreach.ingest --app A --raw leads_raw.json` | Nhận lead thô → lọc, chấm điểm, khử trùng lặp toàn portfolio → ghi `leads/` |
| `python -m timi_growth.outreach.queue --date D [--limit N]` | Xếp hàng đợi DM (giới hạn mỗi ngày, ưu tiên theo expected_value) |
| `python -m timi_growth.outreach.log --lead L --in/--out --text T [--label X]` | Ghi 1 tin vào conversations (kèm tự đổi trạng thái hợp lệ) |
| `python -m timi_growth.outreach.reply --lead L` | In ngữ cảnh soạn trả lời: hồ sơ + lợi ích đã hứa + lịch sử → agent soạn nháp; kiểm nháp không mâu thuẫn lời hứa cũ |
| `python -m timi_growth.outreach.monitor --today D` | Liệt kê lead cần hành động: quá hạn đăng, cần chụp số đo 24h/3d/7d, cần cảm ơn |
| `python -m timi_growth.outreach.activity --lead L --url U [--window 24h\|3d\|7d --views N --likes N --comments N --shares N --disclosure-ok true\|false] [--ts T]` | Ghi bài đăng/số đo |
| `python -m timi_growth.outreach.state --lead L --to STATUS [--commitment JSON]` | Chuyển trạng thái hợp lệ (vào `agreed` bắt buộc commitment, giữ chỗ benefit, sinh attribution) |
| `python -m timi_growth.outreach.attribution --lead L --app A` | Sinh `ct_param` (+ chỗ cho Offer Code) cho lead |
| `python -m timi_growth.outreach.profile --lead L [--today D] [--format json\|md]` | Chỉ đọc. Hồ sơ 360° một lead: lead, tóm tắt hội thoại (số tin vào/ra, tin cuối, nhãn cuối, nháp chưa gửi), lời hứa/benefit (commitment, benefit, offer_code, ct_param, cpp_id), bài đăng + số đo mỗi mốc, lượt tải theo `ct_param` (snapshot mới nhất có `downloads_by_ct`), quyền liên hệ (no_contact, quý đã liên hệ, `can_contact_from`) và `next_actions` gợi ý cho agent |
| `python -m timi_growth.outreach.ledger [--app A] [--benefit B] [--quarter Q] [--today D] [--format json\|md]` | Chỉ đọc. Sổ cái lợi ích: mỗi dòng một lead có commitment (benefit, offer_code, cpp_id, ct_param, status, due_date, đã đăng, số đo mới nhất, downloads_by_ct) + tổng theo benefit (capacity/used/remaining/holders) + cảnh báo (`over_capacity`, `unknown_benefit`, `missing_attribution`, `missing_offer_code`, `used_mismatch`) |
| `python -m timi_growth.outreach.recontact --today D [--app A] [--format json\|md]` | Chỉ đọc. Người đủ điều kiện liên hệ lại ở quý hiện tại (đã liên hệ quý trước, không declined, không dính no_contact còn hiệu lực), nhóm `posted_well` / `measured_closed` / `no_reply`, xếp theo số đo tốt nhất rồi score, kèm `skipped` + lý do |
| `python -m timi_growth.analytics.snapshot --app A --input asc.json` | Chuẩn hóa dữ liệu ASC thô → `snapshots/` |
| `python -m timi_growth.analytics.report --week D` | Báo cáo tuần + đánh giá kill criteria (giữ/sửa/dừng) |
| `python -m timi_growth.review_ops.triage --input reviews.json` | Phân loại review (bug/feature/praise/rating-risk), xuất nháp trả lời + backlog |

Cờ chung của mọi CLI outreach: `--root DIR` (mặc định `TIMI_PORTFOLIO_DIR`), `--today D`, `--ts T` (để test/chạy lại có thể lặp).

## 4. TimiKit (Swift Package, iOS 16+)
Sản phẩm: `ReviewPrompt` (quy tắc hỏi review: sau N lần dùng thành công, không quá 1 lần/60 ngày, dùng `SKStoreReviewController`/`requestReview`), `ShareLink` helper (nội dung chia sẻ + link `ct=`), `AttributionLink` (dựng URL App Store có `ct`/`pt`), `OfferCodeRedeemer` (mở URL đổi mã `apps.apple.com/redeem?ctx=offercodes&id=<asc_id>&code=<code>`), `PromoFeedClient` (giải mã feed JSON tĩnh: `{schema_version, cards:[{id, app_id, title, body, cta_url, audience_tags, locales}]}`; chỉ đọc, hết hạn cache 24h, lỗi thì im lặng), `OptInCard` (dữ liệu thẻ opt-in, không tự bật theo dõi). Không thu thập dữ liệu cá nhân, không mạng ngoài trừ feed; có thể tắt toàn bộ bằng một cờ.

## 5. Tuân thủ
Có dòng công khai quan hệ quảng cáo khi lead nhận lợi ích (`disclosure_required: true`). Với app có cờ `kids`, không quảng bá hướng tới trẻ em, không thu thập dữ liệu trẻ em. Tin nhắn chỉ soạn nháp, owner duyệt và gửi.

## Quy ước bổ sung (v1.1)
- `queue/*.yml` có `schema_version` tùy chọn; `draft` là trường chính thức của dòng conversation.
- Snapshot ASC có thể thêm `asc.downloads_by_ct: {<ct_param>: N}` (tùy chọn) để tính lượt tải theo lead.
- `kill_criteria` viết theo cú pháp đo được: `ngày 21: top 10 <từ khóa> <QG> và >=3 <đơn vị>/ngày`; chuỗi khác cho kết quả "sửa".
- Feed TimiKit: `locales` hoặc `audience_tags` rỗng = khớp mọi giá trị. `pt` (provider token) trong `AttributionLink` là tùy chọn, mặc định không dùng.
- Con số tạm owner chỉnh: giới hạn DM/ngày theo nền tảng (X-JP 10, IG-KR 8, X-US-kids 10), ngưỡng mở rộng ngoài 3 app (trả lời ≥15%, đăng ≥50%), sức chứa lợi ích trong `benefits.yml`.

## Quy ước bổ sung (v1.2)
- `snapshots/*.json`: `rating.average` có thể `null` khi chưa có rating; `asc.downloads_by_ct` là trường chính thức trong schema.
- Dữ liệu Store Growth (tùy chọn, validate khi có): `offer_codes.yml` (chỉ id lô, KHÔNG lưu giá trị mã), `cpp.yml` (`pages: [{cpp_id*, app_id*, name*, locale*, status*: draft|submitted|live|retired, ppid, url, audience_tag}]`; `live` bắt buộc có `ppid` và `url` chứa `ppid`), `promo_cards.yml` (nguồn thẻ promo) và `feed/promo_feed.json` (feed TimiKit sinh từ `promo_cards.yml`: `cta_url` = `store_url` + `?ct=xpromo`, chỉ app `live`; app cờ `kids` không dùng feed).
- CLI mới: `store_growth.feed [--check]` (sinh/kiểm feed), `store_growth.audit [--app A] [--today D]` (mục còn thiếu mỗi app: từ khóa, kill criteria đo được, launch_date, snapshot, CPP live, lợi ích, lô Offer Code, thẻ feed), `outreach.attribution --cpp <cpp_id>` (gắn `ppid` vào `product_page_url`), `outreach.log --draft-of <ts nháp>`, `outreach.reply --template <tình huống> [--ts T]`.
- Mẫu DM có đủ `ja ko en vi zh` (quốc gia: JP, KR, VN, TW, còn lại en) và `dm-intro-plain` khi hết lợi ích; nhãn lợi ích trong DM lấy theo `kind` và ngôn ngữ người nhận (`outreach/config.py: BENEFIT_LABELS`), không dùng mô tả nội bộ trong `benefits.yml`.
- Giới hạn DM/ngày theo nhóm trong `outreach/config.py: PLATFORM_DM_LIMITS` (X-JP 10, IG-KR 8, X-US-kids 10), áp song song với trần chung 20.
- Cờ `kids`: `ingest` loại lead có dấu hiệu dưới 18 (tuổi trong bio, học sinh, `is_minor`/`targets_children`; bỏ qua nếu bio có từ phụ huynh/giáo viên); `reply --check-draft` chặn nháp nói với trẻ em hoặc xin dữ liệu trẻ em.
- Chặn tại `outreach.log`: intro lần 2 trong quý khi chưa được trả lời, nhắc (`reminder`) quá 1 lần, gửi cho lead trong `no_contact`. `outreach.queue` đóng (`closed`) lead `new` nằm trong `no_contact`. `reply --check-draft` kiểm mâu thuẫn với benefit đã gắn trong hàng đợi DM (không chỉ `commitment`).
- `registry.validate`: file queue cũ không báo `no_contact` nếu lead đã được liên hệ (status khác new/queued).
- `review_ops.triage` không có cờ `--root` (đọc `--input`, in ra stdout).

## Quy ước bổ sung (v1.3)
- Ba view chỉ-đọc `outreach.profile`, `outreach.ledger`, `outreach.recontact` (không ghi file, không đổi trạng thái). Cờ chung: `--root DIR`, `--today D` (bắt buộc với `recontact`), `--format json|md` (mặc định `json`). Lỗi (vd lead không tồn tại) in `{"error": ...}` và thoát mã 1.
- `cpp_id` suy ra từ `product_page_url` trong `attribution.yml`: `ppid=<ppid>` tra `cpp.yml` (không có thì trả chính `ppid`), hoặc `cpp=<cpp_id>`. `downloads_by_ct` lấy từ snapshot mới nhất (ngày <= `--today`) có trường này; không có thì `null`.
- `recontact`: chỉ xét lead từng được liên hệ (tin `out` đã gửi hoặc `last_contacted_at`) ở quý trước hoặc cũ hơn và chưa liên hệ trong quý hiện tại; loại `declined`, no_contact còn hiệu lực (`expires` đã qua thì được). Nhóm: `posted_well` (status `posted`, bài đăng có disclosure), `measured_closed` (`measured`/`closed` có bài đăng tốt), `no_reply` (`no_reply` hoặc `sent` chưa được trả lời).

## CHANGELOG
- v1 (2026-12-05): bản đầu.
- v1.1 (2026-12-05): thêm `outreach.state`, cờ `--root/--today/--ts`, cờ `outreach.activity`, quy ước bổ sung ở trên.
- v1.2 (2026-12-05): schema snapshot (rating null, downloads_by_ct), `offer_codes/cpp/promo_cards/feed`, `store_growth.{feed,audit}`, cờ `--draft-of/--template/--cpp`, quy tắc kids/quý/no_contact ở mức CLI, mẫu DM vi/zh, giới hạn DM theo nhóm.
- v1.3 (2026-12-06): thêm view chỉ-đọc `outreach.profile`, `outreach.ledger`, `outreach.recontact` (`--format json|md`).
