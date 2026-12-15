# Playbook: tìm lead trên Instagram (Hàn Quốc), chỉ đọc qua Chrome
Mục tiêu: tạo `leads_raw.json` cho `outreach.ingest`. Agent chỉ ĐỌC, không like/follow/đăng/DM.

## Cách tìm (Chrome của owner, tab đã đăng nhập sẵn)
1. Tìm hashtag theo `seed_keywords` (tiếng Hàn) và xem tab "최근 게시물".
2. Mở hồ sơ: handle, bio, followers, 6-12 bài gần nhất (caption, ts, url).
3. Ghi JSON: `{"leads":[{platform:"instagram", handle, profile_url, country:"KR", language:"ko", followers, bio, recent_posts:[{text,ts,url}], audience_tags}]}`.

## Tín hiệu chất lượng
- Caption nói về chủ đề của app, đăng đều trong 14 ngày.
- Followers 1k-10k, comment thật; có cách liên hệ công khai (DM mở / email trong bio).
- Tài khoản cá nhân/nhà sáng tạo nhỏ, không phải trang thương mại lớn.
- Tránh: bot, mua follower (like/comment bất thường), đã là 협찬 dày đặc.

## Điều cấm
- Không gửi hàng loạt, không tự gửi; owner gửi từ hàng đợi (tối đa 20/ngày).
- Một lần mỗi quý mỗi người; từ chối thì dừng hẳn.
- Bài đăng nhận lợi ích phải có 광고/협찬 表示 rõ ràng; ghi nhận disclosure_ok khi kiểm.
- Không nhắm trẻ em; app có cờ kids không quảng bá hướng tới trẻ.
