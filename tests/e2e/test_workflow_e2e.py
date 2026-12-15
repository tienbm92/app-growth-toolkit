"""E2E toàn workflow phân phối trên BẢN SAO dữ liệu thật (timi-portfolio); registry.validate sạch sau mỗi bước."""
import json
import shutil
from pathlib import Path

import pytest
import yaml

from timi_growth.analytics import report, snapshot
from timi_growth.outreach import activity, attribution, ingest, log, monitor, queue, reply, state
from timi_growth.registry.validate import validate
from timi_growth.review_ops import triage

PORTFOLIO = Path(__file__).resolve().parents[3] / "timi-portfolio"
pytestmark = pytest.mark.skipif(not (PORTFOLIO / "apps.yml").exists(), reason="không có timi-portfolio")


@pytest.fixture
def R(tmp_path):
    dst = tmp_path / "p"
    shutil.copytree(PORTFOLIO, dst, ignore=shutil.ignore_patterns(".git"))
    return dst


class Runner:
    def __init__(self, root, tmp, capsys):
        self.root, self.tmp, self.capsys = root, tmp, capsys
        self.trail = []

    def run(self, mod, *args, expect=0):
        rc = mod.main([*map(str, args), "--root", str(self.root)])
        out = self.capsys.readouterr().out
        assert rc == expect, f"{mod.__name__} {args}: rc={rc}\n{out}"
        errs = validate(self.root)
        assert errs == [], f"validate lỗi sau {mod.__name__} {args}: {errs}"
        self.trail.append((mod.__name__.rsplit('.', 1)[-1], rc))
        try:
            return json.loads(out)
        except ValueError:
            return out

    def raw(self, name, data):
        p = self.tmp / name
        p.write_text(json.dumps(data, ensure_ascii=False))
        return p

    def lead(self, lid):
        return yaml.safe_load((self.root / "leads" / f"{lid}.yml").read_text())

    def status(self, lid):
        return self.lead(lid)["status"]


@pytest.fixture
def X(R, tmp_path, capsys):
    return Runner(R, tmp_path, capsys)


def jp(handle, followers=4200, **kw):
    d = {"platform": "x", "handle": handle, "country": "JP", "language": "ja", "followers": followers,
         "bio": "勉強垢", "audience_tags": ["students-jp"],
         "recent_posts": [{"text": "redsheetで暗記", "ts": "2026-12-03T10:00:00Z"}]}
    d.update(kw)
    return d


def test_full_lifecycle_sampleapp(X):
    raw = X.raw("raw.json", {"leads": [jp("e2ea"), jp("e2eb", 2500), jp("tiny", 50),
                                       {**jp("usguy"), "country": "US", "language": "en"}]})
    res = X.run(ingest, "--app", "sampleapp", "--raw", raw, "--today", "2026-12-05")
    assert {a["lead_id"] for a in res["accepted"]} == {"x-e2ea", "x-e2eb"} and len(res["rejected"]) == 2
    q = X.run(queue, "--date", "2026-12-06")
    assert [i["lead_id"] for i in q["items"]] == ["x-e2ea", "x-e2eb"] and q["items"][0]["benefit_id"] == "sampleapp-pro-code"
    assert "オファーコード" in q["items"][0]["draft_text"]
    assert X.status("x-e2ea") == "queued"
    X.run(log, "--lead", "x-e2ea", "--out", "--text", "intro #PR", "--label", "intro", "--ts", "2026-12-06T09:00:00Z")
    assert X.status("x-e2ea") == "sent"
    X.run(log, "--lead", "x-e2ea", "--in", "--text", "コードは?", "--label", "question_benefit", "--ts", "2026-12-07T09:00:00Z")
    assert X.status("x-e2ea") == "negotiating"
    ctx = X.run(reply, "--lead", "x-e2ea", "--today", "2026-12-07")
    assert ctx["promised"][0]["benefit_id"] == "sampleapp-pro-code" and ctx["history"]
    # nháp mâu thuẫn lời hứa / vượt 1 mã / thiếu công khai
    X.run(reply, "--lead", "x-e2ea", "--check-draft", "コード3個 差し上げます", "--benefit", "sampleapp-pro-code",
          "--today", "2026-12-07", expect=1)
    X.run(reply, "--lead", "x-e2ea", "--check-draft", "feature slotに変更 #PR", "--benefit", "sampleapp-feature-slot",
          "--today", "2026-12-07", expect=1)
    ok = X.run(reply, "--lead", "x-e2ea", "--check-draft", "Pro用コードを1つ送ります #PR", "--benefit",
               "sampleapp-pro-code", "--today", "2026-12-07", "--save", "--ts", "2026-12-07T10:00:00Z")
    X.run(log, "--lead", "x-e2ea", "--out", "--text", "Pro用コードを1つ送ります #PR", "--label", "interested",
          "--draft-of", ok["saved"], "--ts", "2026-12-07T11:00:00Z")
    # chuyển trạng thái sai / thiếu commitment
    X.run(state, "--lead", "x-e2ea", "--to", "posted", expect=1)
    X.run(state, "--lead", "x-e2ea", "--to", "agreed", expect=1)
    cm = json.dumps({"platform": "x", "kind": "post", "due_date": "2026-12-14", "benefit_id": "sampleapp-pro-code", "app_id": "sampleapp"})
    X.run(state, "--lead", "x-e2ea", "--to", "agreed", "--commitment", cm, "--ts", "2026-12-08T09:00:00Z")
    lead = X.lead("x-e2ea")
    assert lead["attribution"]["ct_param"] == "ld-e2ea-sampleapp"
    used = {b["benefit_id"]: b["used_this_quarter"] for b in yaml.safe_load((X.root / "benefits.yml").read_text())["benefits"]}
    assert used["sampleapp-pro-code"] == 1
    X.run(state, "--lead", "x-e2ea", "--to", "awaiting_post", "--ts", "2026-12-08T10:00:00Z")
    over = X.run(monitor, "--today", "2026-12-15")
    assert [a["action"] for a in over["actions"] if a["lead_id"] == "x-e2ea"] == ["overdue_post"]
    url = "https://x.com/e2ea/status/1"
    X.run(activity, "--lead", "x-e2ea", "--url", url, "--ts", "2026-12-10T10:00:00Z", expect=1)   # thiếu disclosure
    X.run(activity, "--lead", "x-e2ea", "--url", url, "--disclosure-ok", "true", "--ts", "2026-12-10T10:00:00Z")
    assert X.status("x-e2ea") == "posted"
    acts = [a["action"] for a in X.run(monitor, "--today", "2026-12-11")["actions"] if a["lead_id"] == "x-e2ea"]
    assert acts == ["capture_24h", "thank"]
    for w, v, t in (("24h", 900, "2026-12-11"), ("3d", 1500, "2026-12-13"), ("7d", 2100, "2026-12-17")):
        X.run(activity, "--lead", "x-e2ea", "--url", url, "--window", w, "--views", v, "--ts", f"{t}T10:00:00Z")
    assert X.status("x-e2ea") == "measured"
    X.run(activity, "--lead", "x-e2ea", "--url", url, "--window", "7d", "--views", 1, expect=1)    # trùng mốc
    assert [a["action"] for a in X.run(monitor, "--today", "2026-12-17")["actions"] if a["lead_id"] == "x-e2ea"] == ["thank"]
    X.run(log, "--lead", "x-e2ea", "--out", "--text", "ありがとう", "--label", "thanks", "--ts", "2026-12-17T11:00:00Z")
    assert not [a for a in X.run(monitor, "--today", "2026-12-17")["actions"] if a["lead_id"] == "x-e2ea"]
    X.run(state, "--lead", "x-e2ea", "--to", "closed", "--ts", "2026-12-17T12:00:00Z")
    assert X.status("x-e2ea") == "closed"
    # snapshot + report + triage
    asc = X.raw("asc.json", {"impressions": 300, "page_views": 40, "downloads": 5, "paid_conversions": 1, "window_days": 14,
                             "data_through": "2026-12-16", "downloads_by_ct": {"ld-e2ea-sampleapp": 2},
                             "ranks": [{"country": "JP", "keyword": "redsheet", "rank": 42, "top_ratings": [611]}],
                             "captured_at": "2026-12-18T07:30:00Z"})
    X.run(snapshot, "--app", "sampleapp", "--input", asc, "--date", "2026-12-18")
    rep = X.run(report, "--week", "2026-12-18")
    assert rep["verdicts"]["sampleapp"] == "sửa"
    md = (X.root / "reports" / "week_2026-12-18.md").read_text()
    assert "tỷ lệ trả lời: 100.0% (1/1" in md and "x-e2ea: 2" in md
    rv = X.raw("rev.json", [{"id": "1", "rating": 1, "text": "crashes all the time", "locale": "en-US"},
                            {"id": "2", "rating": 5, "text": "最高です", "locale": "ja"}])
    assert triage.main(["--input", str(rv)]) == 0
    out = X.capsys.readouterr().out
    assert "rating-risk" in out and "praise" in out
    assert validate(X.root) == []


def test_error_branches(X):
    # lead trong no_contact không vào được; decline tự thêm no_contact; lần 2 trong quý bị chặn
    nc = yaml.safe_load((X.root / "no_contact.yml").read_text())
    nc["entries"].append({"lead_id": "x-blocked", "platform": "x", "handle": "blocked", "reason": "declined",
                          "since": "2026-10-01", "expires": None})
    (X.root / "no_contact.yml").write_text(yaml.safe_dump(nc))
    res = X.run(ingest, "--app", "sampleapp", "--raw", X.raw("r.json", [jp("blocked"), jp("dec1"), jp("dup1")]), "--today", "2026-12-05")
    assert [r["reason"] for r in res["rejected"]] == ["no_contact"]
    X.run(queue, "--date", "2026-12-06")
    for h in ("dec1", "dup1"):
        X.run(log, "--lead", f"x-{h}", "--out", "--text", "intro #PR", "--label", "intro", "--ts", "2026-12-06T09:00:00Z")
    X.run(log, "--lead", "x-dup1", "--out", "--text", "lại #PR", "--label", "intro", "--ts", "2026-12-09T09:00:00Z", expect=1)
    X.run(log, "--lead", "x-dec1", "--in", "--text", "no thanks", "--label", "decline", "--ts", "2026-12-07T09:00:00Z")
    assert X.status("x-dec1") == "declined"
    assert "x-dec1" in {e["lead_id"] for e in yaml.safe_load((X.root / "no_contact.yml").read_text())["entries"]}
    X.run(log, "--lead", "x-dec1", "--out", "--text", "x", "--ts", "2026-12-08T09:00:00Z", expect=1)
    X.run(ingest, "--app", "democam", "--raw", X.raw("r2.json", [{**jp("dec1"), "country": "KR", "language": "ko"}]), "--today", "2026-12-08")
    # benefit hết sức chứa: hạ capacity còn 1, lead thứ hai không agreed được
    b = yaml.safe_load((X.root / "benefits.yml").read_text())
    for x in b["benefits"]:
        if x["benefit_id"] == "sampleapp-feature-slot":
            x["quarterly_capacity"] = 1
    (X.root / "benefits.yml").write_text(yaml.safe_dump(b, allow_unicode=True))
    X.run(ingest, "--app", "sampleapp", "--raw", X.raw("r3.json", [jp("capa"), jp("capb")]), "--today", "2026-12-05")
    X.run(queue, "--date", "2026-12-10")
    cm = json.dumps({"platform": "x", "kind": "post", "due_date": "2026-12-20", "benefit_id": "sampleapp-feature-slot", "app_id": "sampleapp"})
    for h, rc in (("capa", 0), ("capb", 1)):
        for st in ("sent", "replied", "negotiating"):
            X.run(state, "--lead", f"x-{h}", "--to", st)
        X.run(state, "--lead", f"x-{h}", "--to", "agreed", "--commitment", cm, expect=rc)


def test_kids_flag_branch(X):
    us = lambda h, bio: {"platform": "x", "handle": h, "country": "US", "language": "en", "followers": 4000, "bio": bio,
                         "audience_tags": ["parents-en"], "recent_posts": [{"text": "kids screen time", "ts": "2026-12-04T10:00:00Z"}]}
    res = X.run(ingest, "--app", "demotimer", "--raw", X.raw("k.json", [us("momblog", "mom of two"), us("kidch", "I am 10 years old, 5th grade")]),
                "--today", "2026-12-05")
    assert [a["lead_id"] for a in res["accepted"]] == ["x-momblog"] and res["rejected"][0]["reason"].startswith("kids:")
    X.run(queue, "--date", "2026-12-09")
    X.run(reply, "--lead", "x-momblog", "--check-draft", "Hey kids! download DemoTimer", "--today", "2026-12-09", expect=1)
    X.run(reply, "--lead", "x-momblog", "--check-draft", "Happy to answer any questions.", "--today", "2026-12-09")
