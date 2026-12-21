"""Resolve shared indicator and candlestick-pattern series selections."""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass, replace
from inspect import signature
from typing import cast

from core_lib.indicators.registry import IndicatorRegistry
from core_lib.patterns.registry import PatternRegistry
from core_lib.series import (
    DEFAULT_SERIES_HISTORY_DEPTH,
    PairedSeriesState,
    SeriesParam,
    SeriesSpec,
    SeriesState,
    check_history_window_timeframe,
    checked_history_depth,
    normalize_series_name,
    resolve_series_timeframe,
    series_descriptor_parts,
    series_history_depth,
)
from core_lib.series import series_key as series_key


@dataclass(frozen=True, slots=True)
class SplitSeriesDescriptors:
    """Descriptors separated by the registry that owns their names."""

    indicators: tuple[Mapping[str, object], ...]
    patterns: tuple[Mapping[str, object], ...]


@dataclass(frozen=True, slots=True)
class ResolvedSeriesSpec:
    """Bind one registry calculation to the concrete timeframe it runs on.

    ``history_depth`` is how many values of the series a strategy receives: the deciding
    bar's value and ``history_depth - 1`` earlier ones. It is 1 unless a declaration set it.
    """

    spec: SeriesSpec
    timeframe: str
    history_depth: int = DEFAULT_SERIES_HISTORY_DEPTH

    def __post_init__(self) -> None:
        checked_history_depth(self.history_depth)
        if self.history_depth > DEFAULT_SERIES_HISTORY_DEPTH and self.spec.needs_reference_series:
            raise ValueError(
                f"series {self.spec.name} is computed from two symbols and cannot declare "
                f"history_depth {self.history_depth}: a paired series passes only its "
                "deciding value"
            )

    @property
    def identifier(self) -> str:
        return self.spec.identifier

    @property
    def name(self) -> str:
        return self.spec.name

    @property
    def params(self) -> Mapping[str, SeriesParam]:
        return self.spec.params

    @property
    def version(self) -> str:
        return self.spec.version

    @property
    def min_history(self) -> int:
        return self.spec.min_history

    @property
    def undefined_outputs(self) -> tuple[str, ...]:
        return self.spec.undefined_outputs

    @property
    def needs_reference_series(self) -> bool:
        return self.spec.needs_reference_series

    @property
    def required_bars(self) -> int:
        """Return the bars this series needs on its stream: warm-up plus depth minus one."""
        return self.spec.min_history + self.history_depth - 1

    def preload_updates(self, execution_timeframe: str) -> int:
        """Return how many preload bars are updated one by one after the seed.

        A series on the run's timeframe gets its deciding value from the first evaluated
        bar, so it updates ``history_depth - 1`` preload bars. A series on another
        timeframe also takes its current value from the preload, so it updates
        ``history_depth`` bars. A paired series is preloaded from matched pairs instead.
        """
        if self.spec.needs_reference_series:
            raise TypeError(
                "a paired series is preloaded from matched pairs, not by preload_updates"
            )
        if self.timeframe == execution_timeframe:
            return self.history_depth - 1
        return self.history_depth

    def make_state(self) -> SeriesState:
        return self.spec.make_state()

    def make_paired_state(self) -> PairedSeriesState:
        state = self.spec.make_paired_state()
        if not isinstance(state, PairedSeriesState):
            raise TypeError(
                f"series {self.identifier} declares a reference but its state is not paired"
            )
        paired_signatures = tuple(signature(state.seed).parameters) == (
            "candles",
            "reference_candles",
        ) and tuple(signature(state.update).parameters) == ("candle", "reference_candle")
        if not paired_signatures:
            raise TypeError(
                f"series {self.identifier} declares a reference but its state is not paired"
            )
        return state


def assert_disjoint_series_registry_names(
    indicators: IndicatorRegistry,
    patterns: PatternRegistry,
) -> None:
    """Enforce Decision G at raw-name and execution-key levels."""
    indicator_names = {spec.name for spec in indicators.list()}
    pattern_names = patterns.names()
    raw_overlap = sorted(indicator_names & pattern_names)
    if raw_overlap:
        raise ValueError("indicator and pattern registry names overlap: " + ", ".join(raw_overlap))

    indicator_keys = _name_key_map(indicator_names)
    pattern_keys = _name_key_map(pattern_names)
    normalized_overlap = sorted(set(indicator_keys) & set(pattern_keys))
    if normalized_overlap:
        details = ", ".join(
            f"{key} (indicator={indicator_keys[key]}, pattern={pattern_keys[key]})"
            for key in normalized_overlap
        )
        raise ValueError(
            "indicator and pattern registry names overlap after execution-key "
            f"normalization: {details}"
        )


def split_series_descriptors(
    descriptors: Collection[Mapping[str, object]],
    indicators: IndicatorRegistry,
    patterns: PatternRegistry,
    *,
    execution_timeframe: str,
) -> SplitSeriesDescriptors:
    """Route descriptors by case-insensitive registry name ownership."""
    assert_disjoint_series_registry_names(indicators, patterns)
    indicator_names = {spec.name.casefold() for spec in indicators.list()}
    pattern_names = {name.casefold() for name in patterns.names()}
    indicator_descriptors: list[Mapping[str, object]] = []
    pattern_descriptors: list[Mapping[str, object]] = []

    for descriptor in descriptors:
        name, params, declared_timeframe = series_descriptor_parts(descriptor)
        resolve_series_timeframe(declared_timeframe, execution_timeframe)
        normalized = {"name": name, "params": dict(params)}
        folded = name.casefold()
        in_indicators = folded in indicator_names
        in_patterns = folded in pattern_names
        if in_indicators and in_patterns:
            raise ValueError(f"series name is registered in both registries: {name}")
        if in_indicators:
            indicator_descriptors.append(normalized)
        elif in_patterns:
            pattern_descriptors.append(normalized)
        else:
            raise KeyError(f"series is not registered in either registry: {name} {dict(params)}")

    return SplitSeriesDescriptors(tuple(indicator_descriptors), tuple(pattern_descriptors))


def series_specs_from_descriptors(
    descriptors: Collection[Mapping[str, object]],
    indicators: IndicatorRegistry,
    patterns: PatternRegistry,
    *,
    execution_timeframe: str,
) -> list[ResolvedSeriesSpec]:
    """Resolve descriptors from both registries without requiring a non-empty result."""
    resolved: list[ResolvedSeriesSpec] = []
    for descriptor in descriptors:
        name, params, declared_timeframe = series_descriptor_parts(descriptor)
        depth = series_history_depth(descriptor)
        timeframe = resolve_series_timeframe(declared_timeframe, execution_timeframe)
        check_history_window_timeframe(name, depth, timeframe, execution_timeframe)
        split = split_series_descriptors(
            ({"name": name, "params": dict(params), "timeframe": declared_timeframe},),
            indicators,
            patterns,
            execution_timeframe=execution_timeframe,
        )
        specs = [
            *indicators.specs_from_descriptors(split.indicators),
            *patterns.specs_from_descriptors(split.patterns),
        ]
        if len(specs) != 1:
            raise RuntimeError("one series descriptor must resolve to exactly one registry spec")
        resolved.append(ResolvedSeriesSpec(cast(SeriesSpec, specs[0]), timeframe, depth))
    indicator_order = {spec.identifier: index for index, spec in enumerate(indicators.list())}
    resolved.sort(
        key=lambda item: (
            (
                0,
                indicator_order[item.identifier],
                item.timeframe,
            )
            if item.identifier in indicator_order
            else (1, item.name.casefold(), item.timeframe)
        )
    )
    deepest: dict[tuple[str, str], int] = {}
    for item in resolved:
        identity = (item.identifier, item.timeframe)
        deepest[identity] = max(
            deepest.get(identity, DEFAULT_SERIES_HISTORY_DEPTH), item.history_depth
        )
    unique: list[ResolvedSeriesSpec] = []
    seen: set[tuple[str, str]] = set()
    for item in resolved:
        identity = (item.identifier, item.timeframe)
        if identity not in seen:
            seen.add(identity)
            depth = deepest[identity]
            unique.append(
                item if item.history_depth == depth else replace(item, history_depth=depth)
            )
    return unique


def resolve_series_specs(
    mode: str,
    declared: Collection[Mapping[str, object]],
    explicit: Collection[Mapping[str, object]],
    indicators: IndicatorRegistry,
    patterns: PatternRegistry,
    *,
    execution_timeframe: str,
) -> list[ResolvedSeriesSpec]:
    """Resolve auto, explicit, or all selections across both registries.

    ``all`` keeps its historical indicator meaning: every registered indicator.
    Patterns are enabled only when the strategy declared them.

    An empty selection resolves to no specs rather than an error. A strategy that
    reads only candles has nothing to declare, and demanding one series it never
    reads would make the declaration disagree with the code on purpose.
    """
    if mode not in {"auto", "explicit", "all"}:
        raise ValueError("indicator mode must be auto, explicit, or all")
    split_series_descriptors(
        declared,
        indicators,
        patterns,
        execution_timeframe=execution_timeframe,
    )
    split_series_descriptors(
        explicit,
        indicators,
        patterns,
        execution_timeframe=execution_timeframe,
    )
    for descriptor in explicit:
        if "history_depth" in descriptor:
            raise ValueError(
                "explicit series selection cannot set history_depth: "
                f"{descriptor['name']} {dict(cast(Mapping[str, object], descriptor['params']))}"
            )

    selected = _selected_series_specs(
        mode,
        declared,
        explicit,
        indicators,
        patterns,
        execution_timeframe=execution_timeframe,
    )
    deep = [descriptor for descriptor in declared if series_history_depth(descriptor) > 1]
    if not deep:
        return selected
    wanted = {
        (spec.identifier, spec.timeframe): spec.history_depth
        for spec in series_specs_from_descriptors(
            deep,
            indicators,
            patterns,
            execution_timeframe=execution_timeframe,
        )
    }
    chosen = {(spec.identifier, spec.timeframe) for spec in selected}
    missing = sorted(
        f"{identifier}@{timeframe}" for identifier, timeframe in wanted.keys() - chosen
    )
    if missing:
        raise ValueError(
            f"indicator mode {mode} does not compute {', '.join(missing)}, "
            "declared with history_depth above 1"
        )
    return [
        spec
        if wanted.get((spec.identifier, spec.timeframe), DEFAULT_SERIES_HISTORY_DEPTH)
        <= spec.history_depth
        else replace(spec, history_depth=wanted[(spec.identifier, spec.timeframe)])
        for spec in selected
    ]


def _selected_series_specs(
    mode: str,
    declared: Collection[Mapping[str, object]],
    explicit: Collection[Mapping[str, object]],
    indicators: IndicatorRegistry,
    patterns: PatternRegistry,
    *,
    execution_timeframe: str,
) -> list[ResolvedSeriesSpec]:
    if mode == "auto":
        return series_specs_from_descriptors(
            declared,
            indicators,
            patterns,
            execution_timeframe=execution_timeframe,
        )
    if mode == "explicit":
        return series_specs_from_descriptors(
            explicit,
            indicators,
            patterns,
            execution_timeframe=execution_timeframe,
        )
    pattern_names = {name.casefold() for name in patterns.names()}
    declared_patterns = [
        descriptor
        for descriptor in declared
        if str(descriptor.get("name", "")).casefold() in pattern_names
    ]
    return [
        *(ResolvedSeriesSpec(spec, execution_timeframe) for spec in indicators.list()),
        *series_specs_from_descriptors(
            declared_patterns,
            indicators,
            patterns,
            execution_timeframe=execution_timeframe,
        ),
    ]


def _name_key_map(names: Collection[str]) -> dict[str, str]:
    result: dict[str, str] = {}
    for name in sorted(names):
        result.setdefault(normalize_series_name(name), name)
    return result
