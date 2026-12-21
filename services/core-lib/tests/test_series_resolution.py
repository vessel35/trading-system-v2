"""Verify shared indicator/pattern descriptor resolution."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import cast

import pytest
from core_lib.indicators import DEFAULT_REGISTRY
from core_lib.indicators.registry import (
    IndicatorParam,
    IndicatorRegistry,
    IndicatorSpec,
    IndicatorValue,
)
from core_lib.patterns import DEFAULT_PATTERN_REGISTRY
from core_lib.patterns.registry import PatternRegistry, PatternSpec, PatternValue
from core_lib.series import (
    MAX_SERIES_HISTORY_DEPTH,
    SeriesSpec,
    series_descriptor_parts,
    series_history_depth,
)
from core_lib.series_resolution import (
    ResolvedSeriesSpec,
    assert_disjoint_series_registry_names,
    resolve_series_specs,
    series_key,
    series_specs_from_descriptors,
)
from core_lib.types import Candle


class _IndicatorState:
    min_history = 1

    @property
    def warmed_up(self) -> bool:
        return True

    def seed(self, candles: Sequence[Candle]) -> None:
        del candles

    def update(self, candle: Candle) -> IndicatorValue:
        del candle
        return 1.0

    def current(self) -> IndicatorValue:
        return 1.0


class _PatternState:
    min_history = 1

    @property
    def warmed_up(self) -> bool:
        return True

    def seed(self, candles: Sequence[Candle]) -> None:
        del candles

    def update(self, candle: Candle) -> PatternValue:
        del candle
        return {"pat_doji": 0.0}

    def current(self) -> PatternValue:
        return {"pat_doji": 0.0}


class _PairedState:
    def __init__(self) -> None:
        self.samples = 0

    @property
    def warmed_up(self) -> bool:
        return self.samples >= 1

    def seed(
        self,
        candles: Sequence[Candle],
        reference_candles: Sequence[Candle],
    ) -> None:
        assert len(candles) == len(reference_candles)
        assert all(
            candle.close_time == reference.close_time
            for candle, reference in zip(candles, reference_candles, strict=True)
        )
        self.samples = len(candles)

    def update(self, candle: Candle, reference_candle: Candle) -> IndicatorValue:
        assert candle.close_time == reference_candle.close_time
        self.samples += 1
        return {"reference_close": reference_candle.close, "samples": float(self.samples)}


def _indicator(name: str, params: dict[str, IndicatorParam] | None = None) -> IndicatorSpec:
    return IndicatorSpec(
        name=name,
        params={} if params is None else params,
        version="1.0.0",
        pinned_impl="test",
        min_history=1,
        category="test",
        required_inputs=(),
        _vectorized=lambda candles: [1.0 for _ in candles],
        _state_factory=_IndicatorState,
    )


def _pattern(name: str) -> PatternSpec:
    return PatternSpec(
        name=name,
        params={},
        version="1.0.0",
        explicit_min_history=1,
        _vectorized=lambda candles: [{"pat_doji": 0.0} for _ in candles],
        _state_factory=_PatternState,
    )


def _registries() -> tuple[IndicatorRegistry, PatternRegistry]:
    indicators = IndicatorRegistry()
    indicators.register(_indicator("EMA", {"period": 9}))
    indicators.register(_indicator("ATR", {"period": 14}))
    patterns = PatternRegistry()
    patterns.register(_pattern("pat_doji"))
    patterns.register(_pattern("pat_hammer"))
    return indicators, patterns


def _ids(specs: Sequence[SeriesSpec]) -> list[str]:
    return [spec.identifier for spec in specs]


def test_series_key_requires_and_includes_the_resolved_timeframe() -> None:
    spec = _indicator("Bollinger Bands", {"period": 20, "multiplier": 2.0})

    assert series_key(spec, "4h") == "bollinger_bands:multiplier=2,period=20@4h"
    with pytest.raises(ValueError, match="positive minute, hour, or day interval"):
        series_key(spec, "strategy")
    with pytest.raises(TypeError):
        series_key(spec)  # type: ignore[call-arg]


def test_indicator_state_factory_must_match_its_reference_declaration() -> None:
    paired = IndicatorSpec(
        name="PAIRED_PROBE",
        params={},
        version="1.0.0",
        pinned_impl="test",
        min_history=1,
        category="statistics",
        required_inputs=(),
        _vectorized=lambda candles: [1.0 for _ in candles],
        _state_factory=_PairedState,
        needs_reference_series=True,
    )
    undeclared = IndicatorSpec(
        name="UNDECLARED_PAIRED_PROBE",
        params={},
        version="1.0.0",
        pinned_impl="test",
        min_history=1,
        category="statistics",
        required_inputs=(),
        _vectorized=lambda candles: [1.0 for _ in candles],
        _state_factory=_PairedState,
    )
    invalid_paired = IndicatorSpec(
        name="INVALID_PAIRED_PROBE",
        params={},
        version="1.0.0",
        pinned_impl="test",
        min_history=1,
        category="statistics",
        required_inputs=(),
        _vectorized=lambda candles: [1.0 for _ in candles],
        _state_factory=_IndicatorState,
        needs_reference_series=True,
    )

    assert paired.needs_reference_series is True
    assert undeclared.needs_reference_series is False
    assert paired.make_paired_state().__class__ is _PairedState
    with pytest.raises(TypeError, match="does not provide a single-series state"):
        paired.make_state()
    with pytest.raises(TypeError, match="does not provide a paired-series state"):
        undeclared.make_paired_state()
    with pytest.raises(TypeError, match="does not provide a single-series state"):
        undeclared.make_state()
    with pytest.raises(TypeError, match="state is not paired"):
        ResolvedSeriesSpec(invalid_paired, "1h").make_paired_state()


@pytest.mark.parametrize(
    ("mode", "expected"),
    (
        ("auto", ["EMA(period=9)", "pat_doji"]),
        ("explicit", ["ATR(period=14)", "pat_hammer"]),
        ("all", ["ATR(period=14)", "EMA(period=9)", "pat_doji"]),
    ),
)
def test_resolve_series_specs_applies_the_mode_table(
    mode: str,
    expected: list[str],
) -> None:
    indicators, patterns = _registries()
    declared = [
        {"name": "EMA", "params": {"period": 9}},
        {"name": "pat_doji", "params": {}},
    ]
    explicit = [
        {"name": "ATR", "params": {"period": 14}},
        {"name": "PAT_HAMMER", "params": {}},
    ]

    assert (
        _ids(
            resolve_series_specs(
                mode,
                declared,
                explicit,
                indicators,
                patterns,
                execution_timeframe="1h",
            )
        )
        == expected
    )


def test_resolve_series_specs_allows_an_empty_side_and_an_empty_union() -> None:
    indicators, patterns = _registries()

    assert _ids(
        resolve_series_specs(
            "auto",
            [{"name": "pat_doji", "params": {}}],
            (),
            indicators,
            patterns,
            execution_timeframe="1h",
        )
    ) == ["pat_doji"]
    assert _ids(
        resolve_series_specs(
            "auto",
            [{"name": "EMA", "params": {"period": 9}}],
            (),
            indicators,
            patterns,
            execution_timeframe="1h",
        )
    ) == ["EMA(period=9)"]
    # A strategy that reads only candles declares nothing and still runs.
    assert (
        resolve_series_specs(
            "auto",
            (),
            (),
            indicators,
            patterns,
            execution_timeframe="1h",
        )
        == []
    )


def test_resolve_series_specs_reports_an_unknown_name_once() -> None:
    indicators, patterns = _registries()

    with pytest.raises(KeyError, match="series is not registered in either registry: UNKNOWN"):
        resolve_series_specs(
            "auto",
            [{"name": "UNKNOWN", "params": {}}],
            (),
            indicators,
            patterns,
            execution_timeframe="1h",
        )


def test_series_descriptor_timeframe_defaults_and_rejections_are_explicit() -> None:
    indicators, patterns = _registries()
    defaulted = [{"name": "EMA", "params": {"period": 9}}]
    explicit_strategy = [{"name": "EMA", "params": {"period": 9}, "timeframe": "strategy"}]

    assert _ids(
        resolve_series_specs(
            "auto",
            defaulted,
            (),
            indicators,
            patterns,
            execution_timeframe="1h",
        )
    ) == _ids(
        resolve_series_specs(
            "auto",
            explicit_strategy,
            (),
            indicators,
            patterns,
            execution_timeframe="1h",
        )
    )

    with pytest.raises(ValueError, match="execution timeframe must be declared as 'strategy'"):
        resolve_series_specs(
            "auto",
            [{"name": "EMA", "params": {"period": 9}, "timeframe": "1h"}],
            (),
            indicators,
            patterns,
            execution_timeframe="1h",
        )
    resolved = resolve_series_specs(
        "auto",
        [{"name": "EMA", "params": {"period": 9}, "timeframe": "4h"}],
        (),
        indicators,
        patterns,
        execution_timeframe="1h",
    )
    assert [(item.identifier, item.timeframe) for item in resolved] == [("EMA(period=9)", "4h")]
    with pytest.raises(ValueError, match="exactly name, params, and optional timeframe"):
        resolve_series_specs(
            "auto",
            [{"name": "EMA", "params": {"period": 9}, "unknown": True}],
            (),
            indicators,
            patterns,
            execution_timeframe="1h",
        )


def test_resolution_deduplicates_only_the_same_registry_identity_and_timeframe() -> None:
    indicators, patterns = _registries()
    resolved = resolve_series_specs(
        "auto",
        [
            {"name": "EMA", "params": {"period": 9}},
            {"name": "EMA", "params": {"period": 9}, "timeframe": "strategy"},
            {"name": "EMA", "params": {"period": 9}, "timeframe": "4h"},
        ],
        (),
        indicators,
        patterns,
        execution_timeframe="1h",
    )

    assert [(item.identifier, item.timeframe) for item in resolved] == [
        ("EMA(period=9)", "1h"),
        ("EMA(period=9)", "4h"),
    ]


def test_decision_g_is_enforced_after_execution_key_normalization() -> None:
    indicators = IndicatorRegistry()
    indicators.register(_indicator("Pat Hammer"))
    patterns = PatternRegistry()
    patterns.register(_pattern("pat_hammer"))

    with pytest.raises(ValueError, match="execution-key normalization: pat_hammer"):
        assert_disjoint_series_registry_names(indicators, patterns)


# --- issue #66: history_depth declarations ----------------------------------------------------


def _resolve_default(
    descriptors: Sequence[Mapping[str, object]],
    *,
    execution_timeframe: str = "1h",
) -> list[ResolvedSeriesSpec]:
    return series_specs_from_descriptors(
        descriptors,
        DEFAULT_REGISTRY,
        DEFAULT_PATTERN_REGISTRY,
        execution_timeframe=execution_timeframe,
    )


def _select_default(
    mode: str,
    declared: Sequence[Mapping[str, object]],
    explicit: Sequence[Mapping[str, object]] = (),
) -> list[ResolvedSeriesSpec]:
    return resolve_series_specs(
        mode,
        declared,
        explicit,
        DEFAULT_REGISTRY,
        DEFAULT_PATTERN_REGISTRY,
        execution_timeframe="1h",
    )


def test_a_history_depth_declaration_is_checked_with_the_descriptor() -> None:
    key_set = "exactly name, params, and optional timeframe and history_depth"
    with pytest.raises(ValueError, match=key_set):
        series_descriptor_parts({"params": {}, "history_depth": 2})
    with pytest.raises(ValueError, match=key_set):
        series_descriptor_parts({"name": "EMA", "params": {}, "history_depth": 2, "depth": 2})
    with pytest.raises(TypeError, match="name must be a non-empty string"):
        series_descriptor_parts({"name": "", "params": {}, "history_depth": 2})
    with pytest.raises(TypeError, match="params must be a string-keyed mapping"):
        series_descriptor_parts({"name": "EMA", "params": [9], "history_depth": 2})
    with pytest.raises(ValueError, match="timeframe must be strategy"):
        series_descriptor_parts(
            {"name": "EMA", "params": {}, "timeframe": "2x", "history_depth": 2}
        )
    for wrong_type in (True, 2.0, "2"):
        descriptor = {"name": "EMA", "params": {"period": 9}, "history_depth": wrong_type}
        with pytest.raises(TypeError, match="history_depth must be an integer"):
            series_descriptor_parts(descriptor)
        with pytest.raises(TypeError, match="history_depth must be an integer"):
            series_history_depth(descriptor)
    for out_of_range in (0, 101):
        with pytest.raises(ValueError, match="history_depth must be between 1 and 100"):
            series_descriptor_parts(
                {"name": "EMA", "params": {"period": 9}, "history_depth": out_of_range}
            )
    for accepted in (1, 100):
        descriptor = {"name": "EMA", "params": {"period": 9}, "history_depth": accepted}
        assert series_descriptor_parts(descriptor) == ("EMA", {"period": 9}, "strategy")
        assert series_history_depth(descriptor) == accepted
    assert series_history_depth({"name": "EMA", "params": {"period": 9}}) == 1


def test_duplicate_declarations_keep_the_deepest_history() -> None:
    ema: dict[str, object] = {"name": "EMA", "params": {"period": 9}}
    rsi: dict[str, object] = {"name": "RSI", "params": {"period": 14}}
    declared: list[dict[str, object]] = [
        {**rsi},
        {**ema, "history_depth": 3},
        {**ema, "history_depth": 5},
        {**ema},  # a policy's declaration never sets a depth
    ]
    resolved = _resolve_default(declared)
    plain = _resolve_default([rsi, ema, ema, ema])

    assert [(item.identifier, item.timeframe) for item in resolved] == [
        (item.identifier, item.timeframe) for item in plain
    ]
    by_identity = {item.identifier: item.history_depth for item in resolved}
    assert by_identity == {"EMA(period=9)": 5, "RSI(period=14)": 1}

    split = _resolve_default(
        [
            {**ema, "timeframe": "strategy", "history_depth": 3},
            {**ema, "timeframe": "4h", "history_depth": 2},
        ]
    )
    assert [(item.timeframe, item.history_depth) for item in split] == [("1h", 3), ("4h", 2)]


class _CountingSpec:
    """Record every attribute read, to show which construction reads the spec."""

    def __init__(self, reads: list[str]) -> None:
        object.__setattr__(self, "_reads", reads)

    def __getattribute__(self, name: str) -> object:
        if name != "_reads":
            object.__getattribute__(self, "_reads").append(name)
        return object.__getattribute__(self, name)


def test_a_paired_series_refuses_a_history_depth() -> None:
    beta = {"name": "BETA", "params": {"period": 5}}
    with pytest.raises(ValueError, match="two symbols"):
        _resolve_default([{**beta, "history_depth": 2}])
    assert [item.history_depth for item in _resolve_default([beta])] == [1]

    beta_spec = DEFAULT_REGISTRY.get("BETA", {"period": 5})
    ema_spec = DEFAULT_REGISTRY.get("EMA", {"period": 9})
    with pytest.raises(ValueError, match="two symbols"):
        ResolvedSeriesSpec(beta_spec, "1h", 2)
    for wrong in (0, 101):
        with pytest.raises(ValueError, match="between 1 and 100"):
            ResolvedSeriesSpec(ema_spec, "1h", wrong)

    reads: list[str] = []
    ResolvedSeriesSpec(cast(SeriesSpec, _CountingSpec(reads)), "1h")
    assert reads == []


def test_unknown_names_and_parameters_fail_the_same_way_with_a_depth() -> None:
    with pytest.raises(KeyError, match="either registry"):
        _select_default("auto", [{"name": "NOPE", "params": {}, "history_depth": 3}])
    unregistered = {"name": "EMA", "params": {"period": 10}, "history_depth": 3}
    for mode in ("auto", "all"):
        with pytest.raises(KeyError, match="indicator is not registered"):
            _select_default(mode, [unregistered])
    # Without a depth, all mode still does not resolve a declared indicator's parameters.
    assert _select_default("all", [{"name": "EMA", "params": {"period": 10}}])


def test_every_mode_must_compute_a_series_declared_with_a_depth() -> None:
    ema = {"name": "EMA", "params": {"period": 9}}
    deep_ema = {**ema, "history_depth": 3}
    engulfing = {"name": "pat_engulfing", "params": {}, "history_depth": 2}

    auto = _select_default("auto", [deep_ema])
    assert [(item.identifier, item.history_depth) for item in auto] == [("EMA(period=9)", 3)]

    everything = _select_default("all", [deep_ema, engulfing])
    depths = {(item.identifier, item.timeframe): item.history_depth for item in everything}
    assert depths[("EMA(period=9)", "1h")] == 3
    assert depths[("pat_engulfing", "1h")] == 2
    assert {
        depth
        for identity, depth in depths.items()
        if identity[0]
        not in (
            "EMA(period=9)",
            "pat_engulfing",
        )
    } == {1}
    with pytest.raises(ValueError, match="indicator mode all does not compute EMA"):
        _select_default("all", [{**ema, "timeframe": "4h", "history_depth": 3}])

    explicit = _select_default("explicit", [deep_ema], [ema])
    assert [(item.identifier, item.history_depth) for item in explicit] == [("EMA(period=9)", 3)]
    with pytest.raises(ValueError, match="indicator mode explicit does not compute"):
        _select_default("explicit", [deep_ema], [{"name": "RSI", "params": {"period": 14}}])

    for mode in ("auto", "explicit", "all"):
        for depth in (1, 3):
            with pytest.raises(ValueError, match="explicit series selection cannot set"):
                _select_default(mode, [ema], [{**ema, "history_depth": depth}])
    with pytest.raises(ValueError, match="indicator mode must be auto, explicit, or all"):
        _select_default("some", [deep_ema])

    for mode, explicit_items in (("auto", []), ("explicit", [ema]), ("all", [])):
        declared_one = _select_default(mode, [{**ema, "history_depth": 1}], explicit_items)
        undeclared = _select_default(mode, [ema], explicit_items)
        assert declared_one == undeclared


def test_required_bars_and_preload_updates_follow_the_declared_depth() -> None:
    ema = DEFAULT_REGISTRY.get("EMA", {"period": 9})
    beta = DEFAULT_REGISTRY.get("BETA", {"period": 5})
    assert ResolvedSeriesSpec(ema, "1h").required_bars == 9
    assert ResolvedSeriesSpec(ema, "1h", 4).required_bars == 12
    assert ResolvedSeriesSpec(ema, "1h", MAX_SERIES_HISTORY_DEPTH).required_bars == 108
    assert ResolvedSeriesSpec(ema, "1h").preload_updates("1h") == 0
    assert ResolvedSeriesSpec(ema, "1h", 4).preload_updates("1h") == 3
    assert ResolvedSeriesSpec(ema, "4h").preload_updates("1h") == 1
    assert ResolvedSeriesSpec(ema, "4h", 3).preload_updates("1h") == 3
    paired = ResolvedSeriesSpec(beta, "1h")
    assert paired.required_bars == beta.min_history == 6
    with pytest.raises(TypeError, match="matched pairs"):
        paired.preload_updates("1h")
