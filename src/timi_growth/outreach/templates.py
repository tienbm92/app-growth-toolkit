"""Đọc mẫu `templates/dm-<tình huống>.md`; mỗi file có các mục `## ja`, `## ko`, `## en`."""
from __future__ import annotations

import re

from . import _io, config


def lang_for(country: str) -> str:
    return config.COUNTRY_LANG.get(country.upper(), "en")


def load(situation: str, lang: str, templates_dir=None) -> str:
    d = templates_dir or (_io.repo_root() / "templates")
    text = (d / f"dm-{situation}.md").read_text(encoding="utf-8")
    sections = re.split(r"^## (\w+)\s*$", text, flags=re.M)
    by = {sections[i]: sections[i + 1].strip() for i in range(1, len(sections) - 1, 2)}
    return by.get(lang) or by["en"]


def render(situation: str, lang: str, **kw) -> str:
    out = load(situation, lang)
    for k, v in kw.items():
        out = out.replace("{" + k + "}", str(v))
    return out


def benefit_label(kind: str | None, lang: str, app_name: str) -> str:
    """Nhãn lợi ích đúng ngôn ngữ người nhận (không dùng mô tả nội bộ trong benefits.yml)."""
    labels = config.BENEFIT_LABELS.get(kind or "", {})
    text = labels.get(lang) or labels.get("en") or ""
    return text.replace("{app_name}", app_name)
