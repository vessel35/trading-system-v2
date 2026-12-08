"""The only module that reads the database (read-only transactions), plan section 5.1."""

from __future__ import annotations

import gzip
import hashlib
import json
import os
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .config import (
    DATA_END_MS,
    DATA_START_MS,
    EXCHANGE,
    FUNDING_MAX_OFFSET_MS,
    IS_END_MS,
    MINUTE_MS,
    SYMBOLS,
)


class ReadOnlyNotEnforcedError(Exception):
    pass


class CacheCountError(Exception):
    pass


class CacheOrderError(Exception):
    pass


class FundingGapError(Exception):
    pass


class FundingCountError(Exception):
    pass


def coin(symbol: str) -> str:
    return symbol.split("/")[0]


def ms_of(t: datetime) -> int:
    return int(t.timestamp() * 1000)


def months(start_ms: int, end_ms: int) -> list[tuple[int, int, str]]:
    out: list[tuple[int, int, str]] = []
    cur = datetime.fromtimestamp(start_ms / 1000, UTC)
    while ms_of(cur) < end_ms:
        nxt = datetime(cur.year + cur.month // 12, cur.month % 12 + 1, 1, tzinfo=UTC)
        out.append((ms_of(cur), min(ms_of(nxt), end_ms), f"{cur:%Y-%m}"))
        cur = nxt
    return out


@contextmanager
def read_only_tx(conn: Any) -> Iterator[Any]:
    """BEGIN READ ONLY, then verify the server enforces it before any data statement."""
    with conn.transaction():
        conn.execute("SET TRANSACTION READ ONLY")
        row = conn.execute("SHOW transaction_read_only").fetchone()
        if row is None or row[0] != "on":
            raise ReadOnlyNotEnforcedError(row)
        yield conn


def missing_boundaries(seen: set[int]) -> list[int]:
    """Regular 00:00, 08:00, 16:00 settlement minutes in the data range without an event."""
    eight_h = 8 * 3_600_000
    first = -(-DATA_START_MS // eight_h) * eight_h
    return [t for t in range(first, DATA_END_MS, eight_h) if t not in seen]


def gz_bytes(text: str) -> bytes:
    import io

    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", compresslevel=9, mtime=0, filename="") as g:
        g.write(text.encode("utf-8"))
    return buf.getvalue()


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_expected(check_tsv: Path) -> dict[tuple[str, str], tuple[int, int]]:
    out: dict[tuple[str, str], tuple[int, int]] = {}
    for line in check_tsv.read_text().splitlines()[1:]:
        sym, month, _exp, rows, _miss, fund = line.split("\t")
        out[(sym, month)] = (int(rows), int(fund))
    return out


def build(repo: Path, cache_root: Path, dsn: str | None = None) -> dict[str, dict[str, Any]]:
    """Read every (symbol, month) in its own read-only transaction and write the two caches."""
    import psycopg

    check = repo / "docs/research/orange-data-check.tsv"
    expected = read_expected(check)
    check_sha = sha256_file(check)
    tmp_files: list[tuple[Path, Path]] = []
    minute_meta: dict[str, list[dict[str, Any]]] = {"IS": [], "OOS": []}
    funding_meta: dict[str, list[dict[str, Any]]] = {"IS": [], "OOS": []}
    monthly: list[dict[str, Any]] = []
    off_boundary: dict[str, int] = {}
    try:
        with psycopg.connect(dsn or os.environ["COLLECTOR_DATA_DB_URL"]) as conn:
            for sym in SYMBOLS:
                per_year: dict[tuple[str, int], list[str]] = {}
                for m_start, m_end, label in months(DATA_START_MS, DATA_END_MS):
                    with read_only_tx(conn) as c:
                        rows = c.execute(
                            "SELECT time, open, high, low, close, volume FROM ohlcv_futures"
                            " WHERE symbol=%s AND exchange=%s AND timeframe='1m'"
                            " AND time>=%s AND time<%s ORDER BY time",
                            (
                                sym,
                                EXCHANGE,
                                datetime.fromtimestamp(m_start / 1000, UTC),
                                datetime.fromtimestamp(m_end / 1000, UTC),
                            ),
                        ).fetchall()
                    exp_rows = expected[(sym, label)][0]
                    if len(rows) != exp_rows or len(rows) != (m_end - m_start) // MINUTE_MS:
                        raise CacheCountError((sym, label, len(rows), exp_rows))
                    prev = m_start - MINUTE_MS
                    win = "IS" if m_end <= IS_END_MS else "OOS"
                    year = int(label[:4])
                    for r in rows:
                        t = ms_of(r[0])
                        if t % MINUTE_MS or t != prev + MINUTE_MS:
                            raise CacheOrderError((sym, label, t))
                        prev = t
                        per_year.setdefault((win, year), []).append(
                            f"{t},{r[1]},{r[2]},{r[3]},{r[4]},{0 if r[5] is None else r[5]}"
                        )
                    monthly.append(
                        {
                            "symbol": sym,
                            "month": label,
                            "rows": len(rows),
                            "funding_rows": expected[(sym, label)][1],
                        }
                    )
                for (win, year), lines in sorted(per_year.items()):
                    rel = f"{win.lower()}/1m/{coin(sym)}_{year}.csv.gz"
                    path = cache_root / "cache" / rel
                    path.parent.mkdir(parents=True, exist_ok=True)
                    tmp = path.with_name(path.name + ".tmp")
                    tmp.write_bytes(gz_bytes("\n".join(lines) + "\n"))
                    tmp_files.append((tmp, path))
                    minute_meta[win].append(
                        {
                            "path": rel,
                            "symbol": sym,
                            "rows": len(lines),
                            "first_ms": int(lines[0].split(",")[0]),
                            "last_ms": int(lines[-1].split(",")[0]),
                            "sha256": hashlib.sha256(tmp.read_bytes()).hexdigest(),
                        }
                    )
                with read_only_tx(conn) as c:
                    frows = c.execute(
                        "SELECT time, funding_rate FROM funding_rates"
                        " WHERE symbol=%s AND exchange=%s AND time>=%s AND time<%s ORDER BY time",
                        (
                            sym,
                            EXCHANGE,
                            datetime.fromtimestamp(DATA_START_MS / 1000, UTC),
                            datetime.fromtimestamp(DATA_END_MS / 1000, UTC),
                        ),
                    ).fetchall()
                by_win: dict[str, list[tuple[int, str]]] = {"IS": [], "OOS": []}
                seen: set[int] = set()
                for t_raw_dt, rate in frows:
                    t_raw = ms_of(t_raw_dt)
                    t_set = t_raw // MINUTE_MS * MINUTE_MS
                    if t_raw - t_set >= FUNDING_MAX_OFFSET_MS or t_set in seen:
                        raise FundingGapError((sym, t_raw))
                    seen.add(t_set)
                    by_win["IS" if t_set < IS_END_MS else "OOS"].append((t_raw, str(rate)))
                per_month: dict[str, int] = {}
                for t in seen:
                    key = f"{datetime.fromtimestamp(t / 1000, UTC):%Y-%m}"
                    per_month[key] = per_month.get(key, 0) + 1
                for _, _, label in months(DATA_START_MS, DATA_END_MS):
                    if per_month.get(label, 0) != expected[(sym, label)][1]:
                        raise FundingCountError((sym, label))
                eight_h = 8 * 3_600_000
                missing = missing_boundaries(seen)
                if missing:
                    raise FundingGapError((sym, missing[0], "missing 8h boundary"))
                off_boundary[sym] = sum(1 for t in seen if t % eight_h)
                for win, items in by_win.items():
                    rel = f"{win.lower()}/funding/{coin(sym)}.csv"
                    path = cache_root / "cache" / rel
                    path.parent.mkdir(parents=True, exist_ok=True)
                    tmp = path.with_name(path.name + ".tmp")
                    tmp.write_text("".join(f"{a},{b}\n" for a, b in items), encoding="utf-8")
                    tmp_files.append((tmp, path))
                    funding_meta[win].append(
                        {
                            "path": rel,
                            "symbol": sym,
                            "rows": len(items),
                            "first_raw_ms": items[0][0] if items else None,
                            "last_raw_ms": items[-1][0] if items else None,
                            "sha256": hashlib.sha256(tmp.read_bytes()).hexdigest(),
                        }
                    )
    except BaseException:
        for tmp, _ in tmp_files:
            tmp.unlink(missing_ok=True)
        raise
    for tmp, final in tmp_files:
        tmp.rename(final)
    manifests: dict[str, dict[str, Any]] = {}
    for win, (lo, hi) in {
        "IS": (DATA_START_MS, IS_END_MS),
        "OOS": (IS_END_MS, DATA_END_MS),
    }.items():
        manifests[win] = {
            "schema": "orange-cache/1",
            "window": win,
            "start_ms": lo,
            "end_ms": hi,
            "symbols": list(SYMBOLS),
            "minute_files": minute_meta[win],
            "funding_files": funding_meta[win],
            "monthly": [
                x for x in monthly if (win == "IS") == (_month_end(x["month"]) <= IS_END_MS)
            ],
            "stage0_check_sha256": check_sha,
            "funding_off_boundary_events": off_boundary,
            "read_only_probe": "on",
        }
        text = json.dumps(manifests[win], sort_keys=True, ensure_ascii=False, indent=2) + "\n"
        (cache_root / "cache" / win.lower()).mkdir(parents=True, exist_ok=True)
        (cache_root / "cache" / win.lower() / "manifest.json").write_text(text, encoding="utf-8")
    return manifests


def _month_end(label: str) -> int:
    y, m = int(label[:4]), int(label[5:])
    return ms_of(datetime(y + m // 12, m % 12 + 1, 1, tzinfo=UTC))
