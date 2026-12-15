---
name: app-distribution
description: Điều phối phân phối app Example Studio (S0-S9) - snapshot số liệu ASC, tìm/lọc/chấm điểm lead, xếp hàng DM, soạn nháp trả lời, giám sát bài đăng, báo cáo tuần và kill criteria. Dùng khi user nói "phân phối", "outreach", "tìm lead", "DM", "báo cáo tuần", "review app", "bài đăng của lead", hoặc chạy theo lịch S1/S7.
---

# app-distribution — Workflow Agent

**Đọc trước: `docs/AGENT_PLAYBOOK.md`** (flow tìm influencer, DM riêng, lịch sử, hồ sơ liên hệ lại, output, benefit/chương trình theo người; agent làm 100%, owner chỉ duyệt + tự gửi). Nguồn sự thật: `timi-grow/timi-growth/docs/CONTRACT.md` (schema + CLI) và `docs/WORKFLOW_DISTRIBUTION.md` (S0-S9). Chi tiết lệnh: `references/commands.md`; việc ai làm: `references/roles.md`.
Chạy mọi lệnh trong `timi-grow/timi-growth`: `TIMI_PORTFOLIO_DIR=../timi-portfolio uv run python -m timi_growth.<module>`. Luôn `registry.validate` trước khi bắt đầu phiên.

## Khi nào kích hoạt
- Theo lịch: **S1** (snapshot hằng ngày) và **S7** (giám sát bài đăng hằng ngày), kèm báo cáo tuần S9.
- Theo yêu cầu: **S3-S5** (ingest lead, attribution, hàng đợi DM), S6c (soạn trả lời), S8 (đo), review (`triage`).
- Không kích hoạt cho: code app, go-live ASC (dùng `ios-asc-golive`), tìm idea (dùng `ios-idea-research`).

## Các bước và lệnh
| Bước | Lệnh |
|---|---|
| S0 | `registry.validate` |
| S1 | `analytics.snapshot --app A --input asc.json` |
| S3 | `outreach.ingest --app A --raw leads_raw.json` |
| S4 | `outreach.attribution --lead L --app A` |
| S5 | `outreach.queue --date D [--limit N]` |
| S6b/d | `outreach.log --lead L --in/--out --text T [--label X]` |
| S6c | `outreach.reply --lead L` |
| S7 | `outreach.monitor --today D`, `outreach.activity --lead L ...` |
| S8 | `outreach.activity --lead L ...` (số đo 24h/3d/7d) |
| Hồ sơ/sổ cái | `outreach.profile --lead L`, `outreach.ledger [--app A]`, `outreach.recontact --today D` |
| S9 | `analytics.report --week D`, `review_ops.triage --input reviews.json`, `store_growth.audit`, `store_growth.feed` |

## Việc của AGENT
Chạy CLI ở trên; đọc trang công khai bằng Chrome **chỉ-đọc** (tìm lead S2, phát hiện bài S7, lấy số đo S8); chuẩn hoá dữ liệu ASC/Chrome ra JSON rồi nạp bằng CLI; chấm điểm/xếp hạng; phân loại trả lời và **soạn nháp** (kiểm không mâu thuẫn lời hứa cũ qua `outreach.reply`); cập nhật trạng thái bằng `outreach.log`/`activity`; báo cáo + Next action. Bước S3 nặng: chia lô 50-100 lead, dùng agent rẻ đọc hồ sơ.

## Việc của OWNER (agent KHÔNG làm thay)
1. **Gửi DM/bình luận/tin nhắn** (S6a, nhắc quá hạn, cảm ơn): agent chỉ đưa nháp trong `queue/` hoặc `conversations/`.
2. **Đăng nhập Chrome** (X, Instagram, ASC): gặp trang đăng nhập thì dừng, nhờ owner đăng nhập trong tab; không nhập mật khẩu/2FA.
3. **Duyệt/sửa nháp** trước khi gửi; quyết định thỏa thuận lợi ích.
4. **Tạo Offer Code** trong ASC (và Custom Product Page nếu dùng), dán vào `attribution.yml`.
5. Quyết định giữ/sửa/dừng khi `analytics.report` báo kill criteria; thêm người vào `no_contact` khi họ từ chối (agent đề xuất).

## Chrome chỉ-đọc
Dùng `mcp__claude-in-chrome__*` (tab của owner, đã đăng nhập): chỉ `navigate`, `read_page`, `get_page_text`, `computer` (chụp/cuộn). Không click Gửi/Đăng/Follow/Like, không điền form, không `javascript_tool` ghi. Ghi lại kết quả đọc ra file JSON hoặc gọi CLI; đính `evidence_path` khi có ảnh. Không dùng trình duyệt tích hợp.

## Quy tắc cứng
Mỗi người 1 lần/quý; trần 20 DM/ngày; lợi ích trong sức chứa; có dòng công khai quan hệ quảng cáo; app cờ `kids` không nhắm trẻ em; không bí mật trong file; không gọi mạng từ code. Playbook nền tảng: `playbooks/platform-*.md`; store: `playbooks/store-growth.md`.
Cuối mỗi phiên: commit + push repo dữ liệu (`timi-portfolio`) và nêu **Next action**.
