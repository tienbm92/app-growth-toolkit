def raw_lead(handle, followers=4200, **kw):
    d = {"platform": "x", "handle": handle, "profile_url": f"https://x.com/{handle}", "country": "JP",
         "language": "ja", "followers": followers, "bio": "高校生 暗記",
         "recent_posts": [{"text": "redsheetで暗記", "ts": "2026-12-03T10:00:00Z", "url": "https://x.com/p/1"}],
         "audience_tags": ["students-jp"]}
    d.update(kw)
    return d
