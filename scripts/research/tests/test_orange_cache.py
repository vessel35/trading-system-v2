"""Cache reader access rule and read-only transaction check (plan 5.1, section 3)."""

from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from orange.cache_build import ReadOnlyNotEnforcedError, missing_boundaries, months, read_only_tx
from orange.cache_read import CacheIntegrityError, CacheReader


class FakeConn:
    def __init__(self, answer: str) -> None:
        self.answer = answer
        self.sent: list[str] = []

    def transaction(self) -> Any:
        from contextlib import nullcontext

        return nullcontext()

    def execute(self, sql: str) -> Any:
        self.sent.append(sql)

        class R:
            def __init__(s, a: str) -> None:
                s.a = a

            def fetchone(s) -> tuple[str]:
                return (s.a,)

        return R(self.answer)


def test_read_only_probe_blocks_data_statements() -> None:
    ok = FakeConn("on")
    with read_only_tx(ok) as c:
        c.execute("SELECT 1")
    assert ok.sent[:2] == ["SET TRANSACTION READ ONLY", "SHOW transaction_read_only"]
    bad = FakeConn("off")
    with pytest.raises(ReadOnlyNotEnforcedError):
        with read_only_tx(bad):
            pass
    assert "SELECT 1" not in bad.sent


def test_month_ranges_end_at_data_end() -> None:
    from orange.config import DATA_END_MS, DATA_START_MS

    ms = months(DATA_START_MS, DATA_END_MS)
    assert len(ms) == 66 and ms[-1][1] == DATA_END_MS and ms[-1][2] == "2026-12"


def make_cache(root: Path, window: str) -> None:
    d = root / "cache" / window.lower()
    (d / "1m").mkdir(parents=True)
    f = d / "1m/BTC_2021.csv.gz"
    with gzip.open(f, "wt") as fh:
        fh.write("0,1,2,0.5,1.5,3\n60000,1.5,2,1,1.8,2\n")
    meta = {"path": f"{window.lower()}/1m/BTC_2021.csv.gz", "symbol": "BTC/USDT:USDT",
            "sha256": hashlib.sha256(f.read_bytes()).hexdigest()}  # fmt: skip
    (d / "manifest.json").write_text(json.dumps({"minute_files": [meta], "funding_files": []}))


def test_reader_reads_and_verifies(tmp_path: Path) -> None:
    make_cache(tmp_path, "IS")
    r = CacheReader.for_is(tmp_path)
    rows = r.minutes("BTC/USDT:USDT")
    assert [x.open_ms for x in rows] == [0, 60000] and rows[0].high == 2.0
    f = tmp_path / "cache/is/1m/BTC_2021.csv.gz"
    f.write_bytes(f.read_bytes() + b"x")
    with pytest.raises(CacheIntegrityError):
        CacheReader.for_is(tmp_path)


def test_oos_cache_has_no_public_constructor(tmp_path: Path) -> None:
    make_cache(tmp_path, "OOS")
    with pytest.raises(PermissionError):
        CacheReader(tmp_path, "OOS")


def test_funding_boundaries_start_at_the_data_start_and_allow_extra_events() -> None:
    from orange.config import DATA_END_MS, DATA_START_MS

    eight_h = 8 * 3_600_000
    full = set(range(DATA_START_MS, DATA_END_MS, eight_h))
    assert missing_boundaries(full) == []
    assert missing_boundaries(full | {DATA_START_MS + 4 * 3_600_000}) == []  # off-grid extra event
    # the opening 00:00 event replaced by an off-grid one is a gap, whatever the count says
    swapped = (full - {DATA_START_MS}) | {DATA_START_MS + 4 * 3_600_000}
    assert missing_boundaries(swapped) == [DATA_START_MS]
    assert missing_boundaries(full - {DATA_START_MS + eight_h}) == [DATA_START_MS + eight_h]
