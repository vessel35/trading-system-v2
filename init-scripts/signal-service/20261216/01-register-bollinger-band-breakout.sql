\set ON_ERROR_STOP on

BEGIN;

INSERT INTO public.strategy_registry (
    strategy_id,
    class_name,
    module_path,
    display_name,
    description,
    strategy_version,
    supported_timeframes,
    required_indicators_json,
    min_history,
    default_params_json,
    is_active,
    is_deprecated
)
VALUES (
    'bollinger-band-breakout',
    'BollingerBandBreakout',
    'trading_plugins.strategies.bollinger_band_breakout',
    'Bollinger Band Breakout 50/1σ (4h)',
    '4시간봉 종가가 50봉 Bollinger 1σ 밴드를 새로 돌파하고 중심선 방향과 RSI(14)가 같은 쪽이면 진입하고, 종가가 중심선을 반대로 넘으면 청산한다. 손절은 ATR(14) 2배(signal-exit-atr 정책), 목표가 없음.',
    '1.0.0',
    ARRAY['4h']::text[],
    '[{"name":"Bollinger Breakout","params":{"multiplier":1.0,"period":50}},{"name":"RSI","params":{"period":14}}]'::jsonb,
    1,
    '{}'::jsonb,
    true,
    false
)
ON CONFLICT (strategy_id) DO UPDATE
SET
    class_name = excluded.class_name,
    module_path = excluded.module_path,
    display_name = excluded.display_name,
    description = excluded.description,
    strategy_version = excluded.strategy_version,
    supported_timeframes = excluded.supported_timeframes,
    required_indicators_json = excluded.required_indicators_json,
    min_history = excluded.min_history,
    default_params_json = excluded.default_params_json
WHERE (
    strategy_registry.class_name,
    strategy_registry.module_path,
    strategy_registry.display_name,
    strategy_registry.description,
    strategy_registry.strategy_version,
    strategy_registry.supported_timeframes,
    strategy_registry.required_indicators_json,
    strategy_registry.min_history,
    strategy_registry.default_params_json
) IS DISTINCT FROM (
    excluded.class_name,
    excluded.module_path,
    excluded.display_name,
    excluded.description,
    excluded.strategy_version,
    excluded.supported_timeframes,
    excluded.required_indicators_json,
    excluded.min_history,
    excluded.default_params_json
);

COMMIT;
