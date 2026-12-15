"""V1: phân loại review ASC -> nhãn, nháp trả lời theo ngôn ngữ, backlog gộp theo chủ đề.

Đầu vào `reviews.json`: list hoặc {"reviews": [...]}; mỗi review {id, rating, text, locale, title?, app_id?}.
Chỉ soạn NHÁP; owner duyệt và trả lời trong ASC. Nháp không hứa ngày sửa/tính năng.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import OrderedDict
from pathlib import Path

BUG, FEATURE, PRAISE, RISK = "bug", "feature", "praise", "rating-risk"

# (chủ đề, từ khóa chữ thường). Khớp chuỗi con; en dùng cụm đủ dài để tránh nhầm.
BUG_TOPICS = {
    "crash": ["crash", "keeps closing", "force quit", "freez", "フリーズ", "落ちる", "強制終了", "クラッシュ", "튕", "강제 종료", "꺼져", "멈춰", "먹통"],
    "not-working": ["doesn't work", "doesnt work", "not working", "stopped working", "broken", "bug", "error", "fail", "動かない", "使えない", "不具合", "エラー", "バグ", "開けない", "작동", "오류", "버그", "안 돼", "안돼", "실행이 안"],
    "performance": ["slow", "lag", "battery", "drain", "重い", "遅い", "発熱", "느려", "렉", "배터리"],
    "purchase-restore": ["restore", "can't purchase", "cant purchase", "charged twice", "購入できない", "復元", "二重", "구매가 안", "복원", "결제가 안"],
}
FEATURE_TOPICS = {
    "feature-request": ["please add", "wish", "would be nice", "would love", "should add", "needs a", "add support", "feature request", "追加してほしい", "追加して", "欲しい", "ほしい", "あったらいい", "対応してほしい", "추가해", "추가 해", "있으면 좋", "지원해", "했으면"],
}
NEGATIVE_TOPICS = {
    "pricing-paywall": ["paywall", "too expensive", "subscription", "pay to", "scam", "ripoff", "rip-off", "課金", "高い", "サブスク", "有料", "詐欺", "비싸", "구독", "유료", "결제 유도"],
    "ads": [" ads", "advert", "広告", "광고"],
}
PRAISE_WORDS = ["love", "great", "awesome", "amazing", "perfect", "excellent", "best app", "helpful", "useful", "thank", "最高", "便利", "助かる", "良い", "いい", "ありがとう", "素晴らしい", "好き", "최고", "좋아", "유용", "편리", "감사", "훌륭"]

DRAFTS = {
    "en": {
        BUG: "Thank you for the report, and sorry for the trouble. We have noted this problem and will look into it. If you can tell us your iOS version and the steps that led to it, that would help a lot.",
        FEATURE: "Thank you for the suggestion. We have added it to our list of ideas and will weigh it in future updates.",
        PRAISE: "Thank you for the kind words, it means a lot to us. We are glad the app is useful to you.",
        RISK: "Thank you for the honest feedback, and sorry the app fell short. We would like to understand what went wrong, so please tell us more through the support link in the app.",
    },
    "ja": {
        BUG: "ご報告ありがとうございます。ご不便をおかけして申し訳ありません。内容を確認し、調査いたします。差し支えなければ、iOSのバージョンと発生した手順を教えていただけると助かります。",
        FEATURE: "ご提案ありがとうございます。いただいた内容は要望リストに追加し、今後のアップデートの検討材料にさせていただきます。",
        PRAISE: "温かいレビューをありがとうございます。お役に立てて嬉しいです。引き続きよろしくお願いいたします。",
        RISK: "率直なご意見ありがとうございます。ご期待に沿えず申し訳ありません。原因を把握したいので、アプリ内のサポートリンクから詳細をお知らせいただけますと幸いです。",
    },
    "ko": {
        BUG: "문제를 알려 주셔서 감사합니다. 불편을 드려 죄송합니다. 내용을 확인하고 살펴보겠습니다. iOS 버전과 문제가 생긴 과정을 알려 주시면 큰 도움이 됩니다.",
        FEATURE: "소중한 제안 감사합니다. 말씀해 주신 내용은 아이디어 목록에 추가해 두고 이후 업데이트에서 검토하겠습니다.",
        PRAISE: "따뜻한 후기를 남겨 주셔서 감사합니다. 도움이 되었다니 기쁩니다.",
        RISK: "솔직한 의견 감사합니다. 기대에 미치지 못해 죄송합니다. 어떤 점이 문제였는지 알고 싶으니 앱 내 지원 링크로 자세히 알려 주시면 감사하겠습니다.",
    },
    "vi": {
        BUG: "Cảm ơn bạn đã báo lỗi, xin lỗi vì sự bất tiện. Chúng tôi đã ghi nhận và sẽ kiểm tra. Nếu bạn cho biết phiên bản iOS và các bước dẫn tới lỗi thì sẽ rất hữu ích.",
        FEATURE: "Cảm ơn góp ý của bạn. Chúng tôi đã ghi vào danh sách ý tưởng và sẽ cân nhắc trong các bản cập nhật sau.",
        PRAISE: "Cảm ơn lời khen của bạn, chúng tôi rất vui vì ứng dụng hữu ích với bạn.",
        RISK: "Cảm ơn phản hồi thẳng thắn và xin lỗi vì ứng dụng chưa đáp ứng. Mong bạn cho biết thêm qua liên kết hỗ trợ trong ứng dụng để chúng tôi hiểu vấn đề.",
    },
}


def lang_of(locale: str | None) -> str:
    code = (locale or "en").replace("_", "-").lower().split("-")[0]
    return code if code in DRAFTS else "en"


def _hits(text: str, topics: dict[str, list[str]]) -> list[str]:
    padded = f" {text.lower()} "
    return [t for t, words in topics.items() if any(w in padded for w in words)]


def classify(review: dict) -> dict:
    text = f"{review.get('title') or ''} {review.get('text') or ''}"
    rating = int(review.get("rating", 0))
    bug_t = _hits(text, BUG_TOPICS)
    feat_t = _hits(text, FEATURE_TOPICS)
    neg_t = _hits(text, NEGATIVE_TOPICS)
    praise = any(w in text.lower() for w in PRAISE_WORDS)
    labels: list[str] = []
    topics: list[str] = []
    if bug_t:
        labels.append(BUG)
        topics += bug_t
    if feat_t:
        labels.append(FEATURE)
        topics += feat_t
    if neg_t:
        topics += neg_t
    if rating <= 2:
        labels.append(RISK)
    if rating >= 4 and not bug_t and (praise or not feat_t):
        labels.append(PRAISE)
    elif rating == 3 and praise and not bug_t and not feat_t:
        labels.append(PRAISE)
    if not labels:
        labels.append(PRAISE if rating >= 4 else RISK if rating <= 3 else PRAISE)
    primary = next(l for l in (BUG, FEATURE, RISK, PRAISE) if l in labels)
    if not topics:
        topics = ["general"]
    return {"labels": labels, "primary": primary, "topics": topics}


def draft_for(review: dict, primary: str) -> dict:
    lang = lang_of(review.get("locale"))
    return {"language": lang, "text": DRAFTS[lang][primary], "draft": True, "sent_by": None}


def triage(reviews: list[dict]) -> dict:
    items = []
    backlog: "OrderedDict[tuple[str, str], dict]" = OrderedDict()
    for r in reviews:
        c = classify(r)
        items.append({
            "id": r.get("id"), "rating": r.get("rating"), "locale": r.get("locale"),
            "app_id": r.get("app_id"), **c, "reply_draft": draft_for(r, c["primary"]),
        })
        for label in c["labels"]:
            if label == PRAISE:
                continue
            for topic in c["topics"]:
                key = (label, topic)
                b = backlog.setdefault(key, {"label": label, "topic": topic, "count": 0, "review_ids": [], "locales": []})
                b["count"] += 1
                b["review_ids"].append(r.get("id"))
                if r.get("locale") not in b["locales"]:
                    b["locales"].append(r.get("locale"))
    ordered = sorted(backlog.values(), key=lambda b: (-b["count"], b["label"], b["topic"]))
    ratings = [int(r.get("rating", 0)) for r in reviews]
    return {
        "schema_version": 1,
        "summary": {"total": len(items), "average_rating": round(sum(ratings) / len(ratings), 2) if ratings else None,
                    "by_primary": {l: sum(1 for i in items if i["primary"] == l) for l in (BUG, FEATURE, RISK, PRAISE)}},
        "reviews": items,
        "backlog": ordered,
    }


def load_reviews(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    reviews = data["reviews"] if isinstance(data, dict) else data
    for r in reviews:
        if "rating" not in r or not 1 <= int(r["rating"]) <= 5:
            raise ValueError(f"review {r.get('id')!r}: rating phải 1..5")
    return reviews


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="timi_growth.review_ops.triage")
    ap.add_argument("--input", required=True)
    args = ap.parse_args(argv)
    try:
        result = triage(load_reviews(Path(args.input)))
    except (OSError, ValueError, KeyError) as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
