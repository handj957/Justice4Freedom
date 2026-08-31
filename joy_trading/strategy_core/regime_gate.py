"""Market-regime gate for strategy signals.

Pure calculation: demotes a strategy.sma_cross Signal to HOLD when the
prevailing market regime makes it unsafe to act on --

  - volatility regime HIGH (or not yet known) -- a crossover during an
    abnormal volatility spike is exactly when whipsaws are most likely, so
    the signal is suppressed rather than traded into.
  - a signal against the established trend -- BUY while TREND_DOWN, or
    SELL while TREND_UP -- is a counter-trend bet this gate does not take.
    RANGING and UNKNOWN trend both fall through to the same treatment as
    UNKNOWN volatility: not enough directional evidence to block a
    same-direction trade, but also nothing to confirm a counter-trend one,
    so only the outright-opposed case is blocked, not RANGING itself.

Unlike strategy_core/rsi_confirmation.py's warm-up handling, an UNKNOWN
*volatility* regime blocks the trade outright (volatility risk is assumed
unsafe until proven otherwise) while an UNKNOWN *trend* regime does not by
itself block a trade (there is simply no directional opinion yet, which is
the same as RANGING for gating purposes) -- these are deliberately
different defaults for two different kinds of missing information, not an
oversight, so they are called out explicitly here rather than left
implicit in the code below.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from data_pipeline.selfcheck_util import run_self_test
from market_regime.trend_regime import TrendRegimePoint
from market_regime.volatility_regime import VolatilityRegimePoint
from strategy.sma_cross import Signal


def apply_regime_gate(
    signals: list[Signal],
    volatility_points: list[VolatilityRegimePoint],
    trend_points: list[TrendRegimePoint],
) -> list[Signal]:
    if not (len(signals) == len(volatility_points) == len(trend_points)):
        raise ValueError(
            f"signals ({len(signals)}), volatility_points ({len(volatility_points)}), "
            f"and trend_points ({len(trend_points)}) must be the same length"
        )

    out: list[Signal] = []
    for sig, vp, tp in zip(signals, volatility_points, trend_points):
        if sig.ts != vp.ts or sig.ts != tp.ts:
            raise ValueError(f"misaligned series at ts={sig.ts}: volatility ts={vp.ts}, trend ts={tp.ts}")

        if sig.signal == "HOLD":
            allowed = True
        elif vp.regime in ("HIGH", "UNKNOWN"):
            allowed = False
        elif sig.signal == "BUY":
            allowed = tp.regime != "TREND_DOWN"
        else:  # SELL
            allowed = tp.regime != "TREND_UP"

        out.append(sig if allowed else Signal(sig.ts, "HOLD", sig.fast_sma, sig.slow_sma))
    return out


def _self_test() -> str:
    buy = Signal(ts=60, signal="BUY", fast_sma=11.0, slow_sma=10.0)
    sell = Signal(ts=60, signal="SELL", fast_sma=9.0, slow_sma=10.0)
    hold = Signal(ts=60, signal="HOLD", fast_sma=10.0, slow_sma=10.0)

    cases = [
        # (signal, volatility_regime, trend_regime) -> expected allowed?
        (buy, "NORMAL", "TREND_UP", True),
        (buy, "NORMAL", "RANGING", True),
        (buy, "LOW", "RANGING", True),
        (buy, "NORMAL", "TREND_DOWN", False),  # counter-trend BUY blocked
        (buy, "HIGH", "TREND_UP", False),  # volatility spike blocks even a trend-aligned BUY
        (buy, "UNKNOWN", "TREND_UP", False),  # unknown volatility blocks outright
        (sell, "NORMAL", "TREND_DOWN", True),
        (sell, "NORMAL", "TREND_UP", False),  # counter-trend SELL blocked
        (hold, "HIGH", "TREND_DOWN", True),  # HOLD is never blocked -- nothing to gate
    ]

    for sig, vol_regime, trend_regime, expect_allowed in cases:
        vp = VolatilityRegimePoint(ts=sig.ts, regime=vol_regime, ratio=1.0 if vol_regime != "UNKNOWN" else None)
        tp = TrendRegimePoint(ts=sig.ts, regime=trend_regime, spread_pct=0.0)
        gated = apply_regime_gate([sig], [vp], [tp])[0]
        expected_signal = sig.signal if expect_allowed else "HOLD"
        assert gated.signal == expected_signal, (
            f"signal={sig.signal} vol={vol_regime} trend={trend_regime}: "
            f"expected {expected_signal}, got {gated.signal}"
        )

    # UNKNOWN trend (warm-up) does not by itself block a same-direction
    # trade when volatility is otherwise fine -- only an outright opposed
    # trend does.
    unknown_trend = TrendRegimePoint(ts=60, regime="UNKNOWN", spread_pct=None)
    normal_vol = VolatilityRegimePoint(ts=60, regime="NORMAL", ratio=1.0)
    assert apply_regime_gate([buy], [normal_vol], [unknown_trend])[0].signal == "BUY"

    try:
        apply_regime_gate([buy], [normal_vol], [])
        raise AssertionError("expected ValueError for mismatched series lengths")
    except ValueError:
        pass

    return "regime gate blocks HIGH/UNKNOWN volatility and counter-trend signals, passes trend-aligned/RANGING signals, never touches HOLD"


if __name__ == "__main__":
    raise SystemExit(run_self_test(_self_test))
