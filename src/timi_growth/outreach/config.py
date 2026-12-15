"""Cấu hình mặc định của outreach engine."""
DAILY_DM_LIMIT = 20
MIN_FOLLOWERS = 500
MAX_FOLLOWERS = 200_000
MIN_SCORE = 30
PLATFORMS = {"x", "instagram", "tiktok", "youtube", "blog"}
FOLLOW_UP_DAYS = 7          # sau khi gửi, quá hạn thì nhắc đánh dấu no_reply
METRIC_WINDOWS = {"24h": 1, "3d": 3, "7d": 7}   # số ngày sau bài đăng
COUNTRY_LANG = {"JP": "ja", "KR": "ko", "VN": "vi", "TW": "zh"}   # còn lại -> en
# Giới hạn DM/ngày theo nhóm (CONTRACT v1.1, owner chỉnh): khóa = (platform, country) hoặc (platform, country, "kids")
PLATFORM_DM_LIMITS = {("x", "JP"): 10, ("instagram", "KR"): 8, ("x", "US", "kids"): 10}
# Nhãn lợi ích theo loại + ngôn ngữ (mô tả trong benefits.yml viết cho owner nên không đưa vào DM)
BENEFIT_LABELS = {
    "offer_code": {"ja": "{app_name}のPro版が無料になるオファーコード", "ko": "{app_name} Pro 무료 오퍼 코드",
                   "vi": "mã Offer Code mở khóa Pro miễn phí của {app_name}", "zh": "{app_name} Pro 免費兌換碼",
                   "en": "a free Pro offer code for {app_name}"},
    "feature_slot": {"ja": "{app_name}への機能リクエスト優先枠", "ko": "{app_name} 기능 제안 우선 슬롯",
                     "vi": "suất ưu tiên góp ý tính năng cho {app_name}", "zh": "{app_name} 功能建議優先名額",
                     "en": "a priority feature-request slot for {app_name}"},
    "shoutout": {"ja": "{app_name}の公式紹介(シャウトアウト)", "ko": "{app_name} 공식 소개(샤라웃)",
                 "vi": "lời giới thiệu (shoutout) từ {app_name}", "zh": "{app_name} 官方推薦(Shoutout)",
                 "en": "a shout-out from {app_name}"},
}
# Dấu hiệu tài khoản trẻ em/vị thành niên (chỉ dùng cho app cờ kids)
MINOR_MAX_AGE = 17
