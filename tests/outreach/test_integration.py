"""G2: kịch bản trọn vẹn qua CLI bằng dữ liệu giả."""
import json
import subprocess
import sys
from pathlib import Path

from .helpers import raw_lead

SRC = str(Path(__file__).resolve().parents[2] / "src")


def run(root, mod, *args, ok=True):
    p = subprocess.run([sys.executable, "-m", f"timi_growth.outreach.{mod}", "--root", str(root), *args],
                       capture_output=True, text=True, env={"PYTHONPATH": SRC, "PATH": ""})
    if ok:
        assert p.returncode == 0, p.stdout + p.stderr
    else:
        assert p.returncode != 0, p.stdout
    return json.loads(p.stdout)


def test_full_scenario(root, raw_file):
    raw = raw_file([raw_lead("scn1", followers=5000), raw_lead("bad", followers=10)])
    res = run(root, "ingest", "--app", "sampleapp", "--raw", str(raw), "--today", "2026-12-05")
    assert [a["lead_id"] for a in res["accepted"]] == ["x-scn1"] and len(res["rejected"]) == 1

    q = run(root, "queue", "--date", "2026-12-05")
    assert q["items"][0]["lead_id"] == "x-scn1" and q["items"][0]["benefit_id"] == "sampleapp-code-q4"

    out = run(root, "log", "--lead", "x-scn1", "--out", "--text", q["items"][0]["draft_text"], "--ts", "2026-12-05T10:00:00Z")
    assert out["status"] == "sent"
    inn = run(root, "log", "--lead", "x-scn1", "--in", "--text", "無料ですか?", "--label", "question_price",
              "--ts", "2026-12-06T08:00:00Z")
    assert inn["status"] == "negotiating"

    ctx = run(root, "reply", "--lead", "x-scn1", "--today", "2026-12-06")
    assert len(ctx["history"]) == 2 and ctx["promised"][0]["benefit_id"] == "sampleapp-code-q4"
    chk = run(root, "reply", "--lead", "x-scn1", "--today", "2026-12-06", "--save",
              "--check-draft", "基本機能は無料です。Proのオファーコードをお送りします。#PR 表記をお願いします。")
    assert chk["ok"] and "saved" in chk
    bad = run(root, "reply", "--lead", "x-scn1", "--today", "2026-12-06",
              "--check-draft", "コード9個あげます #PR", ok=False)
    assert not bad["ok"]

    commit = json.dumps({"platform": "x", "kind": "post", "due_date": "2026-12-10",
                         "benefit_id": "sampleapp-code-q4", "app_id": "sampleapp"})
    run(root, "state", "--lead", "x-scn1", "--to", "agreed", "--commitment", commit, "--ts", "2026-12-07T00:00:00Z")
    run(root, "state", "--lead", "x-scn1", "--to", "awaiting_post", "--ts", "2026-12-07T00:00:00Z")
    run(root, "state", "--lead", "x-scn1", "--to", "queued", ok=False)       # G4 qua CLI
    link = run(root, "attribution", "--lead", "x-scn1", "--app", "sampleapp", "--offer-code", "ZXCV9876")
    assert link["offer_code"] == "ZXCV9876"

    mon = run(root, "monitor", "--today", "2026-12-12")
    assert [a["action"] for a in mon["actions"]] == ["overdue_post"]

    run(root, "activity", "--lead", "x-scn1", "--url", "https://x.com/scn1/9", "--disclosure-ok", "true",
        "--ts", "2026-12-12T09:00:00Z")
    run(root, "activity", "--lead", "x-scn1", "--url", "https://x.com/scn1/9", "--window", "24h", "--views", "300",
        "--ts", "2026-12-13T09:00:00Z")
    run(root, "activity", "--lead", "x-scn1", "--url", "https://x.com/scn1/9", "--window", "7d", "--views", "1500",
        "--ts", "2026-12-19T09:00:00Z")
    st = run(root, "state", "--lead", "x-scn1", "--to", "measured")   # đã measured -> no-op
    assert st["status"] == "measured"
    mon = run(root, "monitor", "--today", "2026-12-20")
    assert {a["action"] for a in mon["actions"]} == {"capture_3d", "thank"}

    # dữ liệu outreach ghi ra phải qua validator của Registry (schema + quy tắc chéo)
    from timi_growth.registry.validate import validate
    errors = validate(root)
    assert errors == [], errors
