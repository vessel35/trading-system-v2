"""Stage 0 check: per symbol and month, count 1-minute rows and funding rows (read-only).

Usage: set -a; . ./.env; set +a; .venv/bin/python scripts/research/verify_data.py > out.tsv
One small query per symbol and month so the development database is never asked for a full scan.
"""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta

import psycopg

SYMBOLS = ["BTC/USDT:USDT", "ETH/USDT:USDT", "SOL/USDT:USDT", "XRP/USDT:USDT"]
START = datetime(2021, 7, 1, tzinfo=UTC)
END = datetime(2026, 12, 4, tzinfo=UTC)


def month_starts() -> list[datetime]:
    out, cur = [], START
    while cur < END:
        out.append(cur)
        cur = datetime(cur.year + cur.month // 12, cur.month % 12 + 1, 1, tzinfo=UTC)
    return out


def main() -> None:
    with psycopg.connect(os.environ["COLLECTOR_DATA_DB_URL"], autocommit=True) as conn:
        conn.read_only = True  # each query is its own read-only statement (chunk locks stay small)
        print("symbol\tmonth\texpected\trows\tmissing\tfunding_rows")
        for sym in SYMBOLS:
            for m in month_starts():
                nxt = min(
                    datetime(m.year + m.month // 12, m.month % 12 + 1, 1, tzinfo=UTC), END
                )
                expected = int((nxt - m) / timedelta(minutes=1))
                rows = conn.execute(
                    "SELECT count(*) FROM ohlcv_futures WHERE symbol=%s AND exchange='binance'"
                    " AND timeframe='1m' AND time>=%s AND time<%s",
                    (sym, m, nxt),
                ).fetchone()[0]
                fund = conn.execute(
                    "SELECT count(*) FROM funding_rates WHERE symbol=%s AND exchange='binance'"
                    " AND time>=%s AND time<%s",
                    (sym, m, nxt),
                ).fetchone()[0]
                print(f"{sym}\t{m:%Y-%m}\t{expected}\t{rows}\t{expected - rows}\t{fund}")


if __name__ == "__main__":
    main()
