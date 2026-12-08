"""Result file serialization and size limits (plan 6.20)."""

from __future__ import annotations

import gzip
from pathlib import Path

import pytest

from orange.artifacts import ResultTooLargeError, fmt, gz, json_bytes, tsv, write_atomic
from orange.simulator import Kind


def test_value_formats() -> None:
    assert fmt(-0.0) == "0.0"
    assert fmt(float("nan")) == "nan"
    assert fmt(float("-inf")) == "-inf"
    assert fmt(None) == ""
    assert fmt(True) == "true"
    assert fmt(Kind.INTRABAR) == "INTRABAR"
    assert fmt(0.1) == "0.1"
    assert fmt(7) == "7"


def test_tsv_and_json_are_deterministic() -> None:
    assert tsv(["a", "b"], [[1, 2.5]]) == b"a\tb\n1\t2.5\n"
    assert json_bytes({"b": 1, "a": float("nan")}) == b'{\n  "a": "nan",\n  "b": 1\n}\n'
    assert gz(b"x") == gz(b"x")
    assert gzip.decompress(gz(b"hello")) == b"hello"


def test_write_atomic_and_limits(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    p = tmp_path / "a" / "f.tsv"
    sha = write_atomic(p, b"abc\n")
    assert p.read_bytes() == b"abc\n" and len(sha) == 64
    assert not list(tmp_path.rglob("*.tmp"))
    with pytest.raises(ResultTooLargeError):
        write_atomic(tmp_path / "big.json", b"x" * (1024 * 1024 + 1), gate_json=True)
    assert not (tmp_path / "big.json").exists()
