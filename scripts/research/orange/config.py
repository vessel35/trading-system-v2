"""Fixed constants and the 144-combination enumeration (plan sections 4.1 and 6.12)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

SYMBOLS = ("BTC/USDT:USDT", "ETH/USDT:USDT", "SOL/USDT:USDT", "XRP/USDT:USDT")
SYMBOL_ORDER = {s: i for i, s in enumerate(SYMBOLS)}
EXCHANGE = "binance"
MINUTE_MS = 60_000
DAY_MS = 86_400_000
DATA_START_MS = 1_625_097_600_000  # 2021-07-01T00:00:00Z
IS_END_MS = 1_735_689_600_000  # 2025-01-01T00:00:00Z
DATA_END_MS = 1_796_342_400_000  # 2026-12-04T00:00:00Z
IS_START_MS = 1_640_995_200_000  # 2022-01-01T00:00:00Z


@dataclass(frozen=True)
class Window:
    name: str
    start_ms: int
    end_ms: int

    @property
    def days(self) -> int:
        return (self.end_ms - self.start_ms) // DAY_MS


WINDOWS = {
    "IS": Window("IS", IS_START_MS, IS_END_MS),
    "OOS": Window("OOS", IS_END_MS, DATA_END_MS),
}
TIMEFRAMES = {"15m": 900_000, "1h": 3_600_000, "4h": 14_400_000}
EXPLORE_TIMEFRAMES = {**TIMEFRAMES, "5m": 300_000}
BAND1_K = 1.0
BAND2_K = 2.0
RSI_PERIOD = 14
ATR_PERIOD = 14
ATR_STOP_MULT = 2.0
REWARD_RISK = 1.5
G1_LEVEL = 50.0
G2_LOW = 30.0
G2_HIGH = 70.0
RETEST_WINDOW = 12
RETEST_MIN_TOUCHES = 1
MIN_TRADES_IS = 30
TIE_MARGIN = Decimal("0.05")
TIE_DECIMALS = 12
DAYS_PER_YEAR = 365
BOOT_BLOCK_DAYS = 10
BOOT_B = 2000
BOOT_B_VERDICT = 10_000
BOOT_B_PVAL = 10_000
BOOT_SEED_PREFIX = "orange-64"
MIN_TRADES_TEST = 30
UNDERPOWERED_TRADES = 250
RANDOM_ENTRY_PROB = 0.05
FUNDING_MAX_OFFSET_MS = 1000
ACCOUNT_RISK = 0.01
ACCOUNT_LEV_CAP = 5.0
MAX_GATE_JSON_BYTES = 1024 * 1024
MAX_RESULT_BYTES = 95 * 1024 * 1024

TF_ORDER = ("15m", "1h", "4h")
FAM_ORDER = ("A", "B")
N_ORDER = (20, 50)
GA_ORDER = ("G1", "G2")
EN_ORDER = ("D1", "D2")
EX_ORDER = ("X1", "X2", "X3")


@dataclass(frozen=True)
class Combo:
    combo_id: int
    tf: str
    family: str
    n: int
    gauge: str
    entry: str
    exit_rule: str

    @property
    def label(self) -> str:
        return f"{self.tf}-{self.family}-{self.n}-{self.gauge}-{self.entry}-{self.exit_rule}"


def enumerate_combos() -> list[Combo]:
    """All 144 combinations, id = ((((tf*2+fam)*2+n)*2+g)*2+e)*3+x."""
    out: list[Combo] = []
    for ti, tf in enumerate(TF_ORDER):
        for fi, fam in enumerate(FAM_ORDER):
            for ni, n in enumerate(N_ORDER):
                for gi, ga in enumerate(GA_ORDER):
                    for ei, en in enumerate(EN_ORDER):
                        for xi, ex in enumerate(EX_ORDER):
                            cid = ((((ti * 2 + fi) * 2 + ni) * 2 + gi) * 2 + ei) * 3 + xi
                            out.append(Combo(cid, tf, fam, n, ga, en, ex))
    return out


@dataclass(frozen=True)
class CostParams:
    fee_rate: float
    entry_slip: float
    exit_slip: float
    gap_mult: float

    @classmethod
    def from_platform(cls) -> CostParams:
        from backtest_service.adapters.cost_model import BacktestCostModel

        p = BacktestCostModel().params
        return cls(
            float(p["futures_taker_fee_rate"]),
            float(p["futures_entry_slippage_rate"]),
            float(p["exit_slippage_rate"]),
            float(p["gap_multiplier"]),
        )

    def scaled(self, k: float) -> CostParams:
        return CostParams(self.fee_rate * k, self.entry_slip * k, self.exit_slip * k, self.gap_mult)


IS_ARTIFACTS = (
    "orange-funding-events-is.tsv",
    "orange-features-is.tsv",
    "orange-trades-is-15m.tsv.gz",
    "orange-trades-is-1h.tsv.gz",
    "orange-trades-is-4h.tsv.gz",
    "orange-metrics-is.tsv",
    "orange-scores-is.tsv",
    "orange-baseline-is.tsv",
    "orange-selection.json",
)
OOS_ARTIFACTS = (
    "orange-funding-events-oos.tsv",
    "orange-features-oos.tsv",
    "orange-trades-oos-15m.tsv.gz",
    "orange-trades-oos-1h.tsv.gz",
    "orange-trades-oos-4h.tsv.gz",
    "orange-metrics-oos.tsv",
    "orange-scores-oos.tsv",
    "orange-oos-distribution.tsv",
    "orange-verdict.json",
)
SELECTION_FILE = "orange-selection.json"
VERDICT_FILE = "orange-verdict.json"
OPEN_RECORD_FILE = "orange-oos-open.json"
MANIFEST_IS_FILE = "orange-cache-manifest-is.json"
MANIFEST_OOS_FILE = "orange-cache-manifest-oos.json"
DOCS_DIR = "docs/research"
CACHE_REL = "var/research/orange"
