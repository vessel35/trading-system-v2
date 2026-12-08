"""Command line: cache | is | oos | explore | verify (plan sections 5 and 13)."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

from . import evaluate as ev
from . import metrics as mt
from .artifacts import json_bytes, tsv, write_atomic
from .cache_read import CacheReader
from .config import (
    CACHE_REL,
    DOCS_DIR,
    EXPLORE_TIMEFRAMES,
    IS_ARTIFACTS,
    MANIFEST_IS_FILE,
    MANIFEST_OOS_FILE,
    OOS_ARTIFACTS,
    OPEN_RECORD_FILE,
    SELECTION_FILE,
    SYMBOLS,
    TIMEFRAMES,
    VERDICT_FILE,
    WINDOWS,
    Combo,
    CostParams,
    Window,
    enumerate_combos,
)
from .oos_gate import (
    GateBusyError,
    GateLock,
    OosAlreadyOpenedError,
    OosGuardError,
    OosIncompleteError,
    OosNotOpenedError,
    SelectionFrozenError,
    git,
    guard_selection_frozen,
    head_of,
    open_gate,
    reader_for_rerun,
)
from .selection import compute_binding, select, sha256_bytes

REPO = Path(__file__).resolve().parents[3]
DOCS = REPO / DOCS_DIR
CACHE_ROOT = REPO / CACHE_REL


def docs_sha(name: str) -> str:
    return sha256_bytes((DOCS / name).read_bytes())


def compute_is(head: str) -> dict[str, bytes]:
    """Every in-sample artifact as bytes, the selection last (needs the other files' hashes)."""
    reader = CacheReader.for_is(CACHE_ROOT)
    data = ev.load_symbols(reader, None, TIMEFRAMES)
    costs = CostParams.from_platform()
    combos = enumerate_combos()
    win = WINDOWS["IS"]
    res, counts = ev.run_trades(data, win, combos, costs, TIMEFRAMES)
    trades = ev.trade_files(res, combos)
    score_rows, sc, elig = ev.scores(res, combos, win)
    files: dict[str, bytes] = {
        IS_ARTIFACTS[0]: ev.funding_file(data, win),
        IS_ARTIFACTS[1]: ev.features_file(counts),
        IS_ARTIFACTS[2]: trades["15m"],
        IS_ARTIFACTS[3]: trades["1h"],
        IS_ARTIFACTS[4]: trades["4h"],
        IS_ARTIFACTS[5]: tsv(ev.METRIC_HEADER, ev.metric_rows(res, combos, win)),
        IS_ARTIFACTS[6]: tsv(ev.SCORE_HEADER, score_rows),
        IS_ARTIFACTS[7]: tsv(ev.BASELINE_HEADER, ev.baseline_rows(data, win, costs, TIMEFRAMES)),
    }
    sel = select(combos, sc, elig)
    binding = compute_binding(
        REPO,
        {n: sha256_bytes(b) for n, b in files.items()},
        reader.manifest_sha256(),
    )
    files[IS_ARTIFACTS[8]] = json_bytes(
        {
            "status": sel.status,
            "steps": sel.steps,
            "selected": ev.combo_dict(sel.selected),
            "fallback_used": sel.fallback_used,
            "optimistic": ev.combo_dict(sel.optimistic),
            "binding": binding,
            "git_head_at_write": head,
        }
    )
    return files


def cmd_cache() -> int:
    from . import cache_build

    with GateLock(REPO):
        guard_selection_frozen(REPO)
        manifests = cache_build.build(REPO, CACHE_ROOT)
    for win, name in (("IS", MANIFEST_IS_FILE), ("OOS", MANIFEST_OOS_FILE)):
        shutil.copyfile(CACHE_ROOT / "cache" / win.lower() / "manifest.json", DOCS / name)
    print({w: len(m["minute_files"]) for w, m in manifests.items()})
    return 0


def cmd_bars() -> int:
    """Aggregate the in-sample cache into bars, one file per symbol and timeframe."""
    from .artifacts import gz

    with GateLock(REPO):
        guard_selection_frozen(REPO)
        reader = CacheReader.for_is(CACHE_ROOT)
        data = ev.load_symbols(reader, None, TIMEFRAMES)
        for sym, sd in data.items():
            for tf, bars in sd.bars.items():
                text = "".join(
                    f"{b.open_ms},{b.open!r},{b.high!r},{b.low!r},{b.close!r},{b.volume!r}\n"
                    for b in bars
                )
                path = CACHE_ROOT / "bars/is" / f"{sym.split('/')[0]}_{tf}.csv.gz"
                write_atomic(path, gz(text.encode()))
                print(path.name, len(bars))
    return 0


def cmd_is() -> int:
    with GateLock(REPO):
        guard_selection_frozen(REPO)
        files = compute_is(head_of(REPO))
        for name in IS_ARTIFACTS:
            write_atomic(DOCS / name, files[name], gate_json=name.endswith(".json"))
    sel = json.loads(files[SELECTION_FILE])
    print(sel["status"], sel["selected"], sel["optimistic"])
    return 0


def oos_files(
    gate_reader: CacheReader, selected: Combo | None, win: Window
) -> tuple[dict[str, bytes], dict[str, Any]]:
    is_reader = CacheReader.for_is(CACHE_ROOT)
    data = ev.load_symbols(is_reader, gate_reader, TIMEFRAMES)
    costs = CostParams.from_platform()
    combos = enumerate_combos()
    res, counts = ev.run_trades(data, win, combos, costs, TIMEFRAMES)
    trades = ev.trade_files(res, combos)
    score_rows, sc, _ = ev.scores(res, combos, win)
    files = {
        OOS_ARTIFACTS[0]: ev.funding_file(data, win),
        OOS_ARTIFACTS[1]: ev.features_file(counts),
        OOS_ARTIFACTS[2]: trades["15m"],
        OOS_ARTIFACTS[3]: trades["1h"],
        OOS_ARTIFACTS[4]: trades["4h"],
        OOS_ARTIFACTS[5]: tsv(ev.METRIC_HEADER, ev.metric_rows(res, combos, win)),
        OOS_ARTIFACTS[6]: tsv(ev.SCORE_HEADER, score_rows),
        OOS_ARTIFACTS[7]: tsv(ev.DIST_HEADER, ev.distribution_rows(res, combos, sc, win)),
    }
    return files, ev.verdict(selected, res, sc, win)


def verdict_bytes(
    ver: dict[str, Any], digests: list[list[str]], rec_sha: str, sel_sha: str
) -> bytes:
    return json_bytes(
        {
            **ver,
            "completion": {
                "open_record_sha256": rec_sha,
                "selection_sha256": sel_sha,
                "oos_files": digests,
            },
        }
    )


def cmd_oos() -> int:
    with GateLock(REPO) as lock:
        gate = open_gate(REPO, CACHE_ROOT, lock)
        sel_d = gate.selection["selected"]
        selected = ev.combo_from(sel_d) if sel_d else None
        files, ver = oos_files(gate.reader, selected, WINDOWS["OOS"])
        digests: list[list[str]] = []
        for name in OOS_ARTIFACTS[:-1]:
            digests.append([f"{DOCS_DIR}/{name}", write_atomic(DOCS / name, files[name])])
        rec_sha = sha256_bytes((DOCS / OPEN_RECORD_FILE).read_bytes())
        write_atomic(
            DOCS / VERDICT_FILE,
            verdict_bytes(ver, digests, rec_sha, gate.selection_sha256),
            gate_json=True,
        )
    print(ver["label"], ver["pooled_mean_r_net"], ver["oos_rank"])
    return 0


def metric_variant(
    name: str,
    combo: Combo,
    data: dict[str, ev.SymbolData],
    costs: CostParams,
    tfs: dict[str, int],
    sim_over: dict[str, Any] | None = None,
    sig_over: dict[str, Any] | None = None,
) -> list[list[object]]:
    rows: list[list[object]] = []
    for wname in ("IS", "OOS"):
        win = WINDOWS[wname]
        res, _ = ev.run_trades(data, win, [combo], costs, tfs, sim_over, sig_over)
        rows += ev.metric_rows(res, [combo], win, tag=f"탐색:{name}")
    return rows


def explore_files(gate_reader: CacheReader, sel_d: dict[str, Any] | None) -> dict[str, bytes]:
    if sel_d is None:
        return {"orange-explore-account.tsv": "해당 없음: 선택 없음\n".encode()}
    sel = ev.combo_from(sel_d)
    is_reader = CacheReader.for_is(CACHE_ROOT)
    tfs = {sel.tf: TIMEFRAMES[sel.tf], "5m": EXPLORE_TIMEFRAMES["5m"]}
    data = ev.load_symbols(is_reader, gate_reader, tfs)
    costs = CostParams.from_platform()
    out: dict[str, bytes] = {}
    # account analysis (6.19), the same trades as the OOS and IS artifacts
    acc_rows: list[list[object]] = []
    for wname in ("IS", "OOS"):
        win = WINDOWS[wname]
        res, _ = ev.run_trades(data, win, [sel], costs, tfs)
        sl = ev.symbol_slices(res, sel.combo_id)
        daily = {c: mt.daily_sums(sl[c], win)[0] for c in ev.COINS[:4]}
        daily["ALL"] = [sum(daily[c][d] for c in ev.COINS[:4]) for d in range(win.days)]
        s_max, frac = mt.leverage_walk(sl["ALL"], win)
        for coin in ev.COINS:
            ann, mdd = mt.account_returns(daily[coin], win.days)
            n, med, p95, mx, over = mt.leverage_stats(sl[coin])
            acc_rows.append(
                ["탐색", sel.label, wname, coin, n, ann, mdd, med, p95, mx, over,
                 s_max if coin == "ALL" else None, frac if coin == "ALL" else None]
            )  # fmt: skip
    out["orange-explore-account.tsv"] = tsv(
        ["tag", "label", "window", "symbol", "n_entries", "annual_return", "max_drawdown",
         "m_median", "m_p95", "m_max", "n_m_over_cap", "sum_m_max", "frac_time_sum_over_cap"],
        acc_rows,
    )  # fmt: skip
    hdr = ev.METRIC_HEADER
    out["orange-explore-cost15.tsv"] = tsv(
        hdr, metric_variant("비용 1.5배", sel, data, costs.scaled(1.5), tfs)
    )
    abl: list[list[object]] = []
    d1 = replace(sel, entry="D1")
    steps: list[tuple[str, dict[str, Any]]] = [
        ("돌파만", dict(use_trend=False, use_gauge=False)),
        ("돌파+추세선", dict(use_gauge=False)),
        ("돌파+추세선+게이지", {}),
    ]
    for nm, ov in steps:
        abl += metric_variant(f"요소 제거:{nm}", d1, data, costs, tfs, None, ov)
    if sel.entry == "D2":
        for nm, ov in steps:
            abl += metric_variant(f"요소 제거:D2 맞춤:{nm}", sel, data, costs, tfs, None, ov)
    out["orange-explore-ablation.tsv"] = tsv(hdr, abl)
    par: list[list[object]] = []
    for m in (1.5, 2.5):
        par += metric_variant(f"ATR 배수 {m}", sel, data, costs, tfs, dict(atr_mult=m))
    if sel.entry == "D2":
        par += metric_variant("리테스트 2회", sel, data, costs, tfs, None, dict(min_touches=2))
        for w in (6, 24):
            par += metric_variant(f"리테스트 대기 {w}봉", sel, data, costs, tfs, None,
                                  dict(retest_window=w))  # fmt: skip
    out["orange-explore-params.tsv"] = tsv(hdr, par)
    out["orange-explore-center-stop.tsv"] = tsv(
        hdr, metric_variant("중앙선 손절", sel, data, costs, tfs, dict(stop_mode="CENTER"))
    )
    out["orange-explore-partial.tsv"] = tsv(
        hdr, metric_variant("분할 청산", sel, data, costs, tfs, dict(partial=True))
    )
    out["orange-explore-5m.tsv"] = tsv(
        hdr, metric_variant("5분봉", replace(sel, tf="5m"), data, costs, tfs)
    )
    yr: list[list[object]] = []
    for wname in ("IS", "OOS"):
        win = WINDOWS[wname]
        res, _ = ev.run_trades(data, win, [sel], costs, tfs)
        sl = ev.symbol_slices(res, sel.combo_id)
        for coin in ev.COINS:
            years = sorted({_year(t.exit_bar_open_ms) for t in sl[coin]})
            for y in years:
                tr = [t for t in sl[coin] if _year(t.exit_bar_open_ms) == y]
                st = mt.trade_stats(tr, win)
                yr.append(["탐색:연도별", sel.label, wname, coin, y, st.n, st.win_rate,
                           st.mean_r_net, st.cum_r])  # fmt: skip
    out["orange-explore-yearly.tsv"] = tsv(
        ["tag", "label", "window", "symbol", "year", "n", "win_rate", "mean_r_net", "cum_r"], yr
    )
    return out


def _year(ms: int) -> int:
    from datetime import UTC, datetime

    return datetime.fromtimestamp(ms / 1000, UTC).year


def cmd_explore() -> int:
    with GateLock(REPO) as lock:
        gate = reader_for_rerun(REPO, CACHE_ROOT, lock)
        files = explore_files(gate.reader, gate.selection["selected"])
        for name, b in files.items():
            write_atomic(DOCS / name, b)
    print(sorted(files))
    return 0


def cmd_verify() -> int:
    rc = 0
    with GateLock(REPO) as lock:
        head_rec = json.loads((DOCS / SELECTION_FILE).read_bytes())["git_head_at_write"]
        files = compute_is(head_rec)
        for name in IS_ARTIFACTS:
            same = (DOCS / name).exists() and (DOCS / name).read_bytes() == files[name]
            print(("same" if same else "DIFF"), name)
            rc |= 0 if same else 1
        try:
            gate = reader_for_rerun(REPO, CACHE_ROOT, lock)
        except OosNotOpenedError:
            print("oos not opened")
            return rc
        except (OosIncompleteError, OosGuardError) as e:
            print(type(e).__name__, e)
            return 3
        sel_d = gate.selection["selected"]
        selected = ev.combo_from(sel_d) if sel_d else None
        of, ver = oos_files(gate.reader, selected, WINDOWS["OOS"])
        for name in OOS_ARTIFACTS[:-1]:
            same = (DOCS / name).read_bytes() == of[name]
            print(("same" if same else "DIFF"), name)
            rc |= 0 if same else 1
        digests = [[f"{DOCS_DIR}/{n}", sha256_bytes(of[n])] for n in OOS_ARTIFACTS[:-1]]
        rec_sha = sha256_bytes((DOCS / OPEN_RECORD_FILE).read_bytes())
        expected = verdict_bytes(ver, digests, rec_sha, gate.selection_sha256)
        same = (DOCS / VERDICT_FILE).read_bytes() == expected
        print(("same" if same else "DIFF"), VERDICT_FILE)
        rc |= 0 if same else 1
        ex = explore_files(gate.reader, gate.selection["selected"])
        for name, b in ex.items():
            p = DOCS / name
            same = p.exists() and p.read_bytes() == b
            print(("same" if same else "DIFF"), name)
            rc |= 0 if same else 1
    return rc


def cmd_report() -> int:
    from . import report

    report.write(DOCS)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="orange")
    ap.add_argument(
        "command", choices=["cache", "bars", "is", "oos", "explore", "verify", "report"]
    )
    args = ap.parse_args(argv)
    try:
        handlers = {
            "cache": cmd_cache,
            "bars": cmd_bars,
            "is": cmd_is,
            "oos": cmd_oos,
            "explore": cmd_explore,
            "verify": cmd_verify,
            "report": cmd_report,
        }
        return handlers[args.command]()
    except (GateBusyError, SelectionFrozenError, OosAlreadyOpenedError) as e:
        print(type(e).__name__, e, file=sys.stderr)
        return 2
    except (OosNotOpenedError, OosIncompleteError, OosGuardError) as e:
        print(type(e).__name__, e, file=sys.stderr)
        return 3


_ = (SYMBOLS, git)

if __name__ == "__main__":
    sys.exit(main())
