"""Deploy the Bollinger band breakout (50, 1 sigma) trend-following strategy on 4h bars.

Source document: docs/samples_for_strategy_agent/08.Bollinger_Band_Breakout_4h.md.

The document enters long on the bar whose close newly breaks above the 50-bar, 1-sigma upper
band (the previous close was at or below the previous upper band) while the middle line is
rising and RSI(14) is at least 50, and short on the mirror below the lower band. It leaves on
the bar whose close crosses back over the middle line, and a 2 x ATR(14) stop with no target
protects the position. The breakout, the trend direction, and the bands are the outputs of the
registered ``Bollinger Breakout`` series (period 50, multiplier 1.0), which computes the
previous bar's comparison itself; the strategy reads only the deciding bar's values. The stop
belongs to the ``signal-exit-atr`` policy, declared with the document's ATR period and
multiple.

Difference table (contract section 6.6), the same rows in the same order as section 7 of the
source document:

- [차이 없음] 중심선 SMA(종가, 50), 밴드 = 중심선 ± 1 x 모표준편차(분모 n): 등록된 Bollinger
  Breakout(period 50, multiplier 1.0)의 middle, upper, lower. 지표 표준 3.13절과 3.10절이며
  연구가 쓴 함수와 같다.
- [값은 원문대로이나 정의는 채움] 추세 방향(같으면 앞 봉의 방향 유지): 같은 series의 trend
  출력(+1 상승, -1 하락). 중심선이 한 번도 움직이지 않은 처음 값 0은 어느 방향도 아니므로 HOLD.
- [값은 원문대로이나 정의는 채움] RSI(14): 등록된 RSI(period 14), Wilder 평활. 원문은 평활
  방식을 적지 않았고 연구가 같은 함수를 썼다.
- [값은 원문대로이나 정의는 채움] ATR(14): signal-exit-atr 정책의 atr_period 14, 등록된
  ATR(period 14), Wilder 평활. 원문은 평활 방식을 적지 않았고 연구가 같은 함수를 썼다.
- [근사함, series.warmup_is_the_longest_requirement] 연구가 지표를 계산한 이력(2021-07-01부터
  계속 계산해 두 창에 이어 씀): Engine이 실행 구간 앞 51봉(Bollinger Breakout의 warm-up이 가장
  길다)으로 모든 series를 데운다. Wilder 평활인 RSI(14)와 ATR(14)는 실행 첫머리에서 다르다.
  중심선과 밴드는 누적 합의 부동소수 끝자리가 데운 이력에 따라 달라 밴드에 아주 가까운 종가의
  돌파 판정이 갈릴 수 있고, 추세 방향은 중심선이 데운 구간에서 한 번도 움직이지 않았을 때 다를
  수 있다. series마다 길게 데우는 선언이 없다. 승인: 2026-12-17, 사용자.
- [차이 없음] 확정된 4시간봉(1분봉을 UTC 4시간 격자로 묶음): supported_timeframes ["4h"].
  플랫폼이 확정 1분봉을 묶는다(candles.resampled_timeframes).
- [차이 없음] 봉 확정 뒤 판단, 다음 봉 시가 체결: 플랫폼의 유일한 체결 시점(run.fill_timing).
  다음 봉 시가는 기준 가격이고 체결가는 슬리피지를 반영한 값이며, 체결 시각은 판단 봉 마감
  1ms 뒤로 기록한다.
- [차이 없음] 롱 조건 1과 2(앞 봉 종가 <= 앞 봉 위쪽 밴드, 판단 봉 종가 > 위쪽 밴드): breakout
  == +1. series가 앞 봉 비교를 스스로 계산하므로 series.history_depth에 걸리지 않는다.
- [차이 없음] 롱 조건 3(추세 상승): trend == +1.
- [차이 없음] 롱 조건 4(RSI(14) >= 50): rsi >= 50.
- [차이 없음] 숏 조건 넷(대칭): breakout == -1, trend == -1, rsi < 50.
- [차이 없음] 보유 중 진입 신호는 버린다: 보유 중에는 EXIT 또는 HOLD만 낸다.
- [차이 없음] 신호 청산 봉의 반대 방향 신호도 버린다: 그 봉은 EXIT만 낸다. 다음 봉은 새로
  평가하며 돌파는 앞 봉이 밴드 안이어야 성립하므로 버린 신호가 되살아나지 않는다.
- [차이 없음] 손절로 닫힌 봉의 진입 신호는 다음 봉 시가에 진입: Engine이 봉 시작에서 보호
  청산을 처리한 뒤 봉 마감에 무포지션으로 전략을 부른다. 체결 봉은 예외다. 그 봉에서는 손절로
  닫히지 않으므로 원문대로면 이 규칙으로 진입했을 신호가 버려진다(아래 "진입한 봉부터" 항목).
- [차이 없음] 신호 청산(롱 종가 < 중심선, 숏 종가 > 중심선, 다음 봉 시가, 진입한 봉부터):
  EXIT. 체결 봉의 마감에서도 포지션을 가진 채 불린다.
- [차이 없음] 손절 거리 = 신호 봉 ATR(14) x 2: signal-exit-atr, default_settings atr_period 14,
  atr_stop_multiple 2.0. 정책은 판단 봉의 ATR을 받는다. 기본값이므로 money_management에 mode만
  적은 실행이 이 값을 쓰고, 실행 설정이 적은 값이 이긴다. money_management를 빼면 manual로
  풀려 실행이 거부된다.
- [능력 부재로 강제됨, money_management.protection_anchored_at_decision_price] 손절가 =
  진입가(신호 다음 봉 시가) -/+ 거리: 판단 봉 종가 -/+ 거리. 정책은 판단 봉 마감에
  DecisionIntent.reference_price(판단 봉 종가)로 계획하고 Engine은 그 손절을 체결 뒤에도 그대로
  보호 가격으로 쓴다. 수량은 판단 봉 종가와 손절의 거리로 정해지므로, 시가가 손절에서 더 멀리
  열린 거래는 위험 예산을 넘을 수 있다. 승인: 2026-12-17, 사용자.
- [차이 없음] 손절은 진입 뒤 움직이지 않는다: money_management.protection_fixed_at_entry.
- [차이 없음] 저가(숏 고가)가 손절가에 닿으면 손절가, 시가가 이미 넘었으면 시가에서 청산:
  플랫폼의 보호 체결 기준가가 같다.
- [능력 부재로 강제됨, execution.protection_checked_from_bar_after_fill] 손절은 진입한 봉부터
  확인: 체결 봉에서는 검사하지 않고 다음 봉부터 검사한다. 체결 봉 안에서 손절가에 닿아도, 그
  봉에서 정산한 funding(문서 6.3절 "funding 정산" 행)이 증거금을 다 쓰지 않았다면 그 봉 마감에
  포지션을 가진 채 불리고, 그 뒤 다른 보유 포지션과 같은 규칙으로 닫힌다. 체결 봉 다음에
  자료 공백이 있거나 실행이 그 봉에서 끝나면 체결 봉을 처리한 뒤에도 남은 포지션은 전략이 무엇을
  내든 문서 6.3절 "자료 끝과 공백" 행대로 닫히고(체결 봉에서 정산한 funding이 증거금을 다 쓴
  포지션은 그 전에 강제청산으로 닫힌다), 다음 봉이 이어져 있으면 종가가 중심선 반대쪽일 때
  그 시가의 신호 청산으로, 아니면 다음 봉부터의 손절(6.3절 "손절의 체결 가격과 시각" 행)이나
  신호 청산, 또는 뒤에 오는 자료 공백이나 실행 끝의 청산으로 닫혀, 손익이 약 -1R로 정해지지
  않는다(더 큰 손실도, 비슷하거나 작은 손실도 될 수 있고 규칙상 이익도 될 수 있다). 여덟째 회차
  실행에서 연구가 진입한 봉에서 손절한 16건(stage_3_1 인수 기록 5.10절의 표본 내 9건과 표본 외
  7건)은 Engine에서도 모두 손실이었고, Engine R(TRADE.r_multiple, -2.137에서 -0.818)은 연구
  거래 파일의 비용 뒤 r_net(-1.03에서 -1.09)과 여섯 건이 0.06R 안, 열 건이 0.19R에서 1.09R
  다르다.
  원문대로면 그 봉에서
  손절로 무포지션이 되어 그 봉의 진입 신호(반대 방향 돌파 포함)로 다음 봉 시가에 진입하지만,
  플랫폼에서는 보유 중이라 그 신호가 버려진다. 여덟째 회차 연구 거래 비교(stage_3_1 인수 기록
  5.10절)에서 이 차이가 열두 건, 연구에만 있는 다섯 건이 모두 버려진 반대 방향 진입이고, 표본
  내 BTC의 2024-02-26 16:00 롱(연구 거래 파일의 비용 전 r_gross +14.57R, 비용 뒤 r_net
  +13.08R)을 놓친 것이 평균 R 0.1145(원문 4절의 비용 뒤 값 0.2114)의 가장 큰 이유로 보인다.
  영향의 서술은 2026-12-20에 보탰고 차이 자체는 바뀌지 않았다.
  승인: 2026-12-17, 사용자.
- [차이 없음] 한 봉에서 손절과 신호 청산이 함께 걸리면 손절이 먼저: 신호 청산을 정하는 판단
  봉에서 손절에도 닿으면 보호 청산이 봉 안에서 먼저 닫고 전략은 그 봉 마감에 무포지션으로
  불린다. 체결 봉은 위 항목의 예외이고, 앞 봉에서 정해진 신호 청산은 아래 항목이다.
- [플랫폼 고정, run.fill_timing, costs.funding_settlement] 앞 봉 마감에 정해진 신호 청산이
  체결되는 봉의 시가가 이미 손절가를 넘은 경우(원문이 말하지 않음): 문서 6.3절 "한 봉 안의 순서"
  행대로 대기 중인 신호 청산이 시가에 먼저 체결되고 보호 검사는 그 뒤라 손절은 일어나지 않는다.
  기록은 SIGNAL_EXIT이고, 청산 슬리피지를 고정 비율로 주든 spread와 impact로 주든 gap_multiplier는
  곱하지 않으며, 체결 시각은 그 봉 시작의 1ms 뒤(6.3절 "판단이 체결되는 시점" 행)이고 기준 가격은
  어느 쪽이든 시가다. costs.funding_settlement의 서술도 봉 시작의 주문 체결이 손절 검사보다 먼저임을
  적고, 이 순서만 다루는 능력 항목은 없다. 원문의 "한 봉에서"는 한 봉 안에서 둘이 함께 걸리는
  경우만 뜻한다는 사용자의 읽기(2026-12-20)에 따라 원문이 정하지 않은 경우로 둔다. 연구도 같은
  순서다(연구 계획 6.6절). 손절로 읽으면 STOP_LOSS와 gap_multiplier(기본값 2)배 슬리피지이며,
  여덟째 회차 실행들(청산 슬리피지 0.01%)에서 열 건, 합계 약 4.04 USDT 차이다. 거래의 수와
  방향은 같다. 청산 시각은 연구에서는 어느 쪽이든 봉 시작이지만, Engine은 손절을 시가에서 넘은
  경우도 봉 마감 시각에 기록하므로(6.3절 "손절의 체결 가격과 시각" 행) 손절로 기록했다면 약 4시간
  늦다.
- [차이 없음] 목표가 없음, 분할 청산 없음: 정책이 목표가를 두지 않는다(take_profit None,
  supports_external_take_profit 거짓). 청산은 전량이다(exit.partial).
- [차이 없음] 쓰지 않는 것(리테스트 진입, 2 sigma 밴드, 분할 청산, 중심선 손절, 목표가): 구현하지
  않는다.
- [빈 값을 정함] 암호화폐 무기한 선물, 롱과 숏 대칭: futures 실행. spot 실행에서는 모든 진입을
  HOLD(bb-breakout-spot-not-in-scope)로 낸다.
- [빈 값을 정함] 종목(5절 미정): 전략은 종목을 제한하지 않고 실행 설정이 고른다. 한 실행은 한
  종목(run.traded_symbols).
- [빈 값을 정함] 기간(5절 미정): 실행 설정이 고른다.
- [차이 없음] 수수료 진입과 청산 각 0.05%: 실행 설정 futures_taker_fee_rate 기본값 0.0005.
- [차이 없음] 슬리피지 진입 0.05%, 청산 0.01%, 시가 갭 손절 2배: 실행 설정 기본값
  futures_entry_slippage_rate 0.0005, exit_slippage_rate 0.0001, gap_multiplier 2.
- [능력 부재로 강제됨, costs.funding_settlement] 실제 funding을 보유 구간에 적용: Engine은
  futures 포지션을 UTC 00, 08, 16시 경계에서만 경계마다 많아야 한 번 정산하고, 경계의 측정값이
  없으면 funding_fallback_rate(기본 0.0001)를 쓴다. 앞 회차의 종류는 근사함이었고 능력 항목이
  생겨 고쳤다. 승인: 2026-12-17, 사용자.
- [능력 부재로 강제됨, costs.funding_settlement, exit.forced_close_at_last_close] funding을
  넣는 경계(연구는 시가 손절 뒤, 봉 안 손절의 봉 마감, 창 끝 시각의 경계를 넣지 않음): Engine은
  봉 안이나 봉 마감의 경계를 봉 시작에서 시가 체결 뒤, 손절 검사 전에 정산하므로 손절된 봉의
  마감 경계와 실행 끝 시각의 경계도 정산한다. 연구는 4시간봉 안에 오는 8시간이 아닌 간격의
  funding 행이 손절된 봉 안에 오면 비용일 때만 넣었고, Engine은 그 행을 정산하지 않는다.
  승인: 2026-12-17, 사용자.
- [빈 값을 정함] 거래당 위험(5절 미정, 참고 분석 1%): 실행 설정 risk_per_trade, 상한 1%
  (risk.max_risk_per_trade), sizing_method 기본값 risk_based. 위험 예산의 거리는 판단 봉
  종가에서 잰다.
- [빈 값을 정함] 레버리지 상한(5절 미정): signal-exit-atr의 leverage_cap 5(정책 기본값, 전략은
  선언하지 않음). 요청 leverage는 명목금액을 가용 현금으로 나눈 값의 올림이다.
- [플랫폼 고정, risk.account_limits, money_management.protection_anchored_at_decision_price]
  수량 반올림과 강제청산을 모델링하지 않음: 플랫폼은 수량, 가격, 금액을 소수 8자리로
  반올림하고(half-even, 가용 증거금에 맞춰 수량을 줄일 때만 버림, 거래소나 종목별 단위는 쓰지
  않음), 체결가에서 손절보다 먼저
  강제청산될 진입을 거부하며, 체결 다음 봉부터 매 봉 강제청산을 검사한다.
- [플랫폼 고정, run.traded_symbols] 네 종목 동시 보유의 계좌 참고 분석: 한 실행은 한 종목이라
  네 종목 합산 계좌 결과는 한 실행으로 재현되지 않는다.
- [플랫폼 고정, exit.forced_close_at_last_close] 연구의 창 끝 청산: 자료 끝에서는 END_OF_DATA로,
  자료 공백에서는 DATA_GAP으로 마지막 확정 봉의 종가를 기준 가격으로 청산한다.
- [차이 없음] 기간 50, 1 sigma, RSI 14, RSI 기준 50: 코드에 고정하고 전략 parameter를 두지 않는다.
  Bollinger Breakout은 (50, 1.0) 한 조합만 등록되어 있다.
- [빈 값을 정함] StrategyProfile 열두 값: 문서 6.2절. 승률과 payoff 범위는 4절 결과가
  뒷받침한다.
- [플랫폼 고정, money_management.live_signal_requirements] 실거래 사용 여부(5절 미정): 백테스트
  경로에서만 돈다. signal-exit-atr은 leverage를 가용 현금으로 정하므로 signal-service가 진입을
  거부한다.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import ClassVar

from core_lib.series import series_key_of
from core_lib.strategy import (
    MoneyManagementSupport,
    ParameterSchema,
    ResolvedConfig,
    StrategyBase,
    StrategyDecisionContract,
    StrategyMetadata,
    StrategyProfile,
)
from core_lib.types import (
    Candle,
    DecisionAction,
    DecisionIntent,
    MarketType,
    Position,
    PositionSide,
)

STRATEGY_ID = "bollinger-band-breakout"

_BREAKOUT_NAME = "Bollinger Breakout"
_BREAKOUT_PARAMS = {"period": 50, "multiplier": 1.0}
_RSI_NAME = "RSI"
_RSI_PARAMS = {"period": 14}
_RSI_THRESHOLD = 50.0
# The registered series encodes its two decisions as +1.0, -1.0, and 0.0 (indicator standard
# section 3.13): breakout above / below / neither, and trend rising / falling / not yet known.
_UP = 1.0
_DOWN = -1.0


class BollingerBandBreakout(StrategyBase):
    """Enter on a fresh 1-sigma band breakout with the trend and RSI; exit at the middle line."""

    STRATEGY_ID: ClassVar[str] = STRATEGY_ID
    VERSION: ClassVar[str] = "1.0.0"

    def __init__(self, config: ResolvedConfig) -> None:
        if config.strategy_id != STRATEGY_ID:
            raise ValueError(f"config is for {config.strategy_id!r}, not {STRATEGY_ID!r}")
        self.config = config

    @classmethod
    def get_metadata(cls) -> StrategyMetadata:
        return StrategyMetadata(
            # [series 1] the series this strategy declares; the registry owns each warm-up
            required_indicators=[
                {"name": "Bollinger Breakout", "params": {"period": 50, "multiplier": 1.0}},
                {"name": "RSI", "params": {"period": 14}},
            ],
            # Only the deciding bar's values are read; the previous bar's comparison is the
            # registered series' own output.
            min_history=1,
            # The source tested 4h bars only.
            supported_timeframes=["4h"],
            profile=StrategyProfile(
                id="bollinger-band-breakout-v1",
                family="trend",
                bar="4h",
                expected_win_rate=(0.24, 0.36),
                expected_payoff=(2.6, 5.1),
                tail_shape="right_fat",
                holding_horizon="multi_day",
                primary_metric="pf",
                risk_adjusted_pref="calmar",
                profit_structure_to_preserve="band-breakout-trend-with-middle-exit",
                envelope_tolerance=0.2,
                envelope_status="provisional",
            ),
            money_management=MoneyManagementSupport(
                supported=("signal-exit-atr",),
                default="signal-exit-atr",
                # The document fixes the stop at 2 x ATR(14) with no target. A run that names
                # only the mode and the screen's first values use these; a run's own settings
                # override them.
                default_settings={"signal-exit-atr": {"atr_period": 14, "atr_stop_multiple": 2.0}},
                supports_external_stop=True,
                supports_external_take_profit=False,
                supports_signal_exit=True,
                supports_pyramiding=False,
            ),
            decision_contract=StrategyDecisionContract.DECISION_INTENT,
        )

    @classmethod
    def get_parameter_schema(cls) -> ParameterSchema:
        """Declare no strategy-owned parameters; the document fixes every value."""
        return ParameterSchema(fields={})

    def analyze(
        self,
        market_data: dict[str, object],
        current_position: Position | None,
    ) -> DecisionIntent | None:
        candle, indicators, timeframe, market_type = _inputs(market_data)
        # [series 2 and 3] the declared series at the deciding bar, keyed for this run
        band = self.outputs(
            indicators[series_key_of(_BREAKOUT_NAME, _BREAKOUT_PARAMS, timeframe)],
            _BREAKOUT_NAME,
        )
        middle = band["middle"]
        close = float(candle.close)

        if current_position is not None:
            if current_position.side is PositionSide.LONG:
                if close < middle:
                    return _decide(candle, DecisionAction.EXIT, "bb-breakout-long-below-middle")
                return _decide(candle, DecisionAction.HOLD, "bb-breakout-long-holding")
            if close > middle:
                return _decide(candle, DecisionAction.EXIT, "bb-breakout-short-above-middle")
            return _decide(candle, DecisionAction.HOLD, "bb-breakout-short-holding")

        breakout = band["breakout"]
        if breakout not in (_UP, _DOWN):
            return _decide(candle, DecisionAction.HOLD, "bb-breakout-none")
        trend = band["trend"]
        rsi = self.number(indicators[series_key_of(_RSI_NAME, _RSI_PARAMS, timeframe)], _RSI_NAME)

        if breakout == _UP:
            if trend != _UP:
                return _decide(candle, DecisionAction.HOLD, "bb-breakout-up-trend-not-rising")
            if rsi < _RSI_THRESHOLD:
                return _decide(candle, DecisionAction.HOLD, "bb-breakout-up-rsi-below-50")
            if market_type is MarketType.SPOT:
                return _decide(candle, DecisionAction.HOLD, "bb-breakout-spot-not-in-scope")
            return _decide(candle, DecisionAction.ENTER_LONG, "bb-breakout-up-long")

        if trend != _DOWN:
            return _decide(candle, DecisionAction.HOLD, "bb-breakout-down-trend-not-falling")
        if rsi >= _RSI_THRESHOLD:
            return _decide(candle, DecisionAction.HOLD, "bb-breakout-down-rsi-not-below-50")
        if market_type is MarketType.SPOT:
            return _decide(candle, DecisionAction.HOLD, "bb-breakout-spot-not-in-scope")
        return _decide(candle, DecisionAction.ENTER_SHORT, "bb-breakout-down-short")


def _inputs(
    market_data: Mapping[str, object],
) -> tuple[Candle, Mapping[str, object], str, MarketType]:
    """Read the four inputs the decision uses without enumerating the series mapping."""
    candle = market_data.get("candle")
    indicators = market_data.get("indicators")
    timeframe = market_data.get("timeframe")
    market_type_value = market_data.get("market_type")
    if not isinstance(candle, Candle):
        raise TypeError("market_data.candle must be Candle")
    if not isinstance(indicators, Mapping):
        raise TypeError("market_data.indicators must be a mapping")
    if not isinstance(timeframe, str):
        raise TypeError("market_data.timeframe must be a string")
    if not isinstance(market_type_value, str | MarketType):
        raise TypeError("market_data.market_type must be a market type or its name")
    return candle, indicators, timeframe, MarketType(market_type_value)


def _decide(candle: Candle, action: DecisionAction, reason: str) -> DecisionIntent:
    return StrategyBase.decide(candle, action, reason, adaptee=STRATEGY_ID)
