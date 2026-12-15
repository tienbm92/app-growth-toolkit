# Playbook: tìm lead trên X (Nhật), chỉ đọc qua Chrome
Mục tiêu: tạo `leads_raw.json` cho `outreach.ingest`. Agent chỉ ĐỌC, không like/follow/đăng/DM.

## Cách tìm (Chrome của owner, tab đã đăng nhập sẵn)
1. Tìm theo `seed_keywords` của app (vd redsheet, studysheet, 勉強垢) tab "最新" và "ユーザー".
2. Mở hồ sơ ứng viên, đọc: handle, bio, followers, 5-10 bài gần nhất (text, ts, url).
3. Ghi vào JSON: `{"leads":[{platform:"x", handle, profile_url, country:"JP", language:"ja", followers, bio, recent_posts:[{text,ts,url}], audience_tags}]}`.

## Tín hiệu chất lượng
- Đăng về chủ đề của app trong 14 ngày gần nhất.
- Followers 1k-10k (đủ ảnh hưởng, còn trả lời DM).
- Tương tác thật dưới bài; bio mô tả người học/ôn thi, không phải tài khoản bán hàng.
- Tránh: tài khoản bot, toàn link affiliate, followers >50k, đã nhắn từ chối (xem no_contact).

## Điều cấm
- Không DM hàng loạt, không tự gửi; owner gửi từng tin từ hàng đợi (tối đa 20/ngày).
- Mỗi người một lần mỗi quý; từ chối là không liên hệ nữa.
- Không hứa lợi ích vượt sức chứa; luôn kèm lời nhắc ghi #PR / 広告 khi họ đăng.
- Không thu thập dữ liệu cá nhân ngoài thông tin công khai; không lưu mật khẩu/token.
