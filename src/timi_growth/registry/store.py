"""Đọc/ghi an toàn dữ liệu portfolio (YAML/JSONL). Ghi nguyên tử, giữ schema_version."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any, Iterable

import yaml

SCHEMA_VERSION = 1
SCHEMAS_DIR = Path(__file__).resolve().parents[3] / "schemas"


class StoreError(Exception):
    pass


class _Loader(yaml.SafeLoader):
    """SafeLoader giữ ngày/giờ dạng chuỗi (khớp JSON Schema)."""


class _Dumper(yaml.SafeDumper):
    pass


for _cls in (_Loader, _Dumper):
    _cls.yaml_implicit_resolvers = {
        k: [(t, r) for t, r in v if t != "tag:yaml.org,2002:timestamp"]
        for k, v in _cls.yaml_implicit_resolvers.items()
    }


def portfolio_root(root: str | os.PathLike | None = None) -> Path:
    """root > $TIMI_PORTFOLIO_DIR > ../timi-portfolio so với repo timi-growth."""
    if root:
        return Path(root).resolve()
    env = os.environ.get("TIMI_PORTFOLIO_DIR")
    if env:
        return Path(env).resolve()
    return (SCHEMAS_DIR.parent.parent / "timi-portfolio").resolve()


def load_schema(name: str) -> dict:
    return json.loads((SCHEMAS_DIR / f"{name}.schema.json").read_text(encoding="utf-8"))


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def read_yaml(path: str | os.PathLike) -> Any:
    try:
        data = yaml.load(Path(path).read_text(encoding="utf-8"), Loader=_Loader)
    except yaml.YAMLError as e:
        raise StoreError(f"{path}: YAML lỗi: {e}") from e
    return data


def write_yaml(path: str | os.PathLike, data: dict) -> None:
    """Ghi nguyên tử; tự thêm schema_version nếu thiếu, từ chối nếu khác phiên bản."""
    if not isinstance(data, dict):
        raise StoreError("dữ liệu YAML gốc phải là mapping")
    sv = data.get("schema_version", SCHEMA_VERSION)
    if sv != SCHEMA_VERSION:
        raise StoreError(f"schema_version {sv!r} không được hỗ trợ")
    out = {"schema_version": SCHEMA_VERSION, **{k: v for k, v in data.items() if k != "schema_version"}}
    _atomic_write(Path(path), yaml.dump(out, Dumper=_Dumper, allow_unicode=True, sort_keys=False))


def read_jsonl(path: str | os.PathLike) -> list[dict]:
    p = Path(path)
    if not p.exists():
        return []
    rows = []
    for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as e:
            raise StoreError(f"{p}:{i}: JSON lỗi: {e}") from e
    return rows


def write_jsonl(path: str | os.PathLike, rows: Iterable[dict]) -> None:
    out = []
    for r in rows:
        r = {"schema_version": SCHEMA_VERSION, **{k: v for k, v in r.items() if k != "schema_version"}}
        out.append(json.dumps(r, ensure_ascii=False))
    _atomic_write(Path(path), "\n".join(out) + ("\n" if out else ""))


def append_jsonl(path: str | os.PathLike, row: dict) -> None:
    """Thêm 1 dòng bằng cách ghi lại toàn bộ file nguyên tử (file nhỏ, an toàn khi crash)."""
    write_jsonl(path, [*read_jsonl(path), row])


def read_lead(root: Path, lead_id: str) -> dict:
    return read_yaml(root / "leads" / f"{lead_id}.yml")


def write_lead(root: Path, lead: dict) -> None:
    write_yaml(root / "leads" / f"{lead['lead_id']}.yml", lead)
