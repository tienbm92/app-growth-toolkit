import pytest

from timi_growth.registry import store


def test_yaml_roundtrip_keeps_dates_as_strings_and_schema_version(tmp_path):
    p = tmp_path / "a.yml"
    store.write_yaml(p, {"x": "2026-12-02", "asc": "1000000001", "t": "tiếng Việt 赤"})
    d = store.read_yaml(p)
    assert d["schema_version"] == 1
    assert d["x"] == "2026-12-02" and d["asc"] == "1000000001" and d["t"] == "tiếng Việt 赤"


def test_write_rejects_other_schema_version(tmp_path):
    with pytest.raises(store.StoreError):
        store.write_yaml(tmp_path / "a.yml", {"schema_version": 2})


def test_write_is_atomic_no_tmp_left(tmp_path):
    store.write_yaml(tmp_path / "a.yml", {"k": 1})
    assert [p.name for p in tmp_path.iterdir()] == ["a.yml"]


def test_jsonl_append_and_read(tmp_path):
    p = tmp_path / "c" / "l.jsonl"
    store.append_jsonl(p, {"a": 1})
    store.append_jsonl(p, {"a": 2, "schema_version": 1})
    rows = store.read_jsonl(p)
    assert [r["a"] for r in rows] == [1, 2] and all(r["schema_version"] == 1 for r in rows)
    assert store.read_jsonl(tmp_path / "none.jsonl") == []


def test_bad_jsonl_raises(tmp_path):
    p = tmp_path / "x.jsonl"
    p.write_text("{bad\n")
    with pytest.raises(store.StoreError):
        store.read_jsonl(p)


def test_portfolio_root_env(monkeypatch, tmp_path):
    monkeypatch.setenv("TIMI_PORTFOLIO_DIR", str(tmp_path))
    assert store.portfolio_root() == tmp_path.resolve()
    assert store.portfolio_root("/tmp") != tmp_path.resolve()
