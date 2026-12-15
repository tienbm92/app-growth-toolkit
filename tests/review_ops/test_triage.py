import json

from timi_growth.review_ops import triage as T

REVIEWS = [
    {"id": "e1", "rating": 1, "locale": "en-US", "text": "App keeps crashing when I open it. Useless."},
    {"id": "e2", "rating": 5, "locale": "en-US", "text": "Love it, great app, thank you!"},
    {"id": "e3", "rating": 4, "locale": "en-GB", "text": "Nice, but please add dark mode."},
    {"id": "j1", "rating": 1, "locale": "ja-JP", "text": "起動するとすぐ落ちる。不具合が多い。"},
    {"id": "j2", "rating": 5, "locale": "ja-JP", "text": "とても便利で助かります。ありがとう！"},
    {"id": "j3", "rating": 4, "locale": "ja", "text": "ウィジェットを追加してほしいです"},
    {"id": "k1", "rating": 2, "locale": "ko-KR", "text": "앱이 자꾸 튕겨요. 오류가 너무 많아요"},
    {"id": "k2", "rating": 5, "locale": "ko-KR", "text": "최고예요 정말 유용합니다"},
    {"id": "k3", "rating": 3, "locale": "ko-KR", "text": "다크 모드 추가해 주세요"},
    {"id": "k4", "rating": 1, "locale": "ko-KR", "text": "구독 결제가 너무 비싸요"},
]


def by_id(res):
    return {r["id"]: r for r in res["reviews"]}


def test_labels_three_languages():
    r = by_id(T.triage(REVIEWS))
    assert r["e1"]["primary"] == "bug" and "rating-risk" in r["e1"]["labels"]
    assert r["e2"]["primary"] == "praise"
    assert r["e3"]["primary"] == "feature"
    assert r["j1"]["primary"] == "bug" and "crash" in r["j1"]["topics"]
    assert r["j2"]["primary"] == "praise"
    assert r["j3"]["primary"] == "feature"
    assert r["k1"]["primary"] == "bug"
    assert r["k2"]["primary"] == "praise"
    assert r["k3"]["primary"] == "feature"
    assert r["k4"]["primary"] == "rating-risk" and "pricing-paywall" in r["k4"]["topics"]


def test_drafts_in_review_language_and_marked_draft():
    r = by_id(T.triage(REVIEWS))
    assert r["e2"]["reply_draft"]["language"] == "en"
    assert "ありがとう" in r["j2"]["reply_draft"]["text"]
    assert r["j2"]["reply_draft"]["language"] == "ja"
    assert r["k2"]["reply_draft"]["language"] == "ko" and "감사" in r["k2"]["reply_draft"]["text"]
    assert all(x["reply_draft"]["draft"] is True for x in r.values())


def test_drafts_make_no_promises():
    for lang, d in T.DRAFTS.items():
        for text in d.values():
            assert "will fix" not in text and "next update" not in text.lower()


def test_unknown_locale_falls_back_to_en():
    assert T.lang_of("de-DE") == "en" and T.lang_of(None) == "en"


def test_backlog_groups_by_topic_across_languages():
    res = T.triage(REVIEWS)
    crash = next(b for b in res["backlog"] if b["label"] == "bug" and b["topic"] == "crash")
    assert crash["count"] == 3 and set(crash["review_ids"]) == {"e1", "j1", "k1"}
    assert res["backlog"][0]["count"] >= res["backlog"][-1]["count"]
    assert all(b["label"] != "praise" for b in res["backlog"])
    feat = next(b for b in res["backlog"] if b["label"] == "feature")
    assert feat["count"] == 3
    assert res["summary"]["total"] == 10


def test_cli(tmp_path, capsys):
    p = tmp_path / "reviews.json"
    p.write_text(json.dumps({"reviews": REVIEWS}), encoding="utf-8")
    assert T.main(["--input", str(p)]) == 0
    assert json.loads(capsys.readouterr().out)["summary"]["total"] == 10
    p.write_text(json.dumps([{"id": "x", "rating": 9, "text": "a"}]))
    assert T.main(["--input", str(p)]) == 1
