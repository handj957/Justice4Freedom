"""RSI confirmation filter for strategy signals.

Pure calculation: demotes a strategy.sma_cross Signal to HOLD when RSI
(indicators.momentum) does not confirm it -- a BUY into an already
overbought market, or a SELL into an already oversold market, is exactly
the false-crossover pattern this filter exists to catch. A bar where RSI
is not yet defined (warm-up) is treated the same as "not confirmed": there
is no basis to approve a trade, so it is demoted rather than passed
through unfiltered, matching this project's rule of never substituting a
default for a check that didn't actually run.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from data_pipeline.selfcheck_util import run_self_test
from data_pipeline.models import Bar
from indicators.momentum import IndicatorPoint, rsi_series
from strategy.sma_cross import Signal, generate_signals


def confirm_with_rsi(
    signals: list[Signal],
    rsi_points: list[IndicatorPoint],
    overbought: float = 70.0,
    oversold: float = 30.0,
) -> list[Signal]:
    if not (0 < oversold < overbought < 100):
        raise ValueError(f"require 0 < oversold < overbought < 100, got oversold={oversold} overbought={overbought}")
    if len(signals) != len(rsi_points):
        raise ValueError(f"signals ({len(signals)}) and rsi_points ({len(rsi_points)}) must be the same length")

    out: list[Signal] = []
    for sig, rp in zip(signals, rsi_points):
        if sig.ts != rp.ts:
            raise ValueError(f"misaligned series: signal ts={sig.ts} vs rsi ts={rp.ts}")

        if sig.signal == "HOLD":
            confirmed = True
        elif rp.value is None:
            confirmed = False
        elif sig.signal == "BUY":
            confirmed = rp.value < overbought
        else:  # SELL
            confirmed = rp.value > oversold

        out.append(sig if confirmed else Signal(sig.ts, "HOLD", sig.fast_sma, sig.slow_sma))
    return out


def _bars(closes: list[float]) -> list[Bar]:
    return [Bar("binance", "BTCUSDT", "1m", 60 * (i + 1), c, c, c, c, 1.0) for i, c in enumerate(closes)]


def _self_test() -> str:
    # A rise steep enough to both cross the SMAs (BUY) and push RSI over
    # 70 by the same bar -- the exact case this filter must catch.
    closes = [10.0] * 20 + [10.0 * (1.08 ** i) for i in range(1, 20)]
    bars = _bars(closes)
    signals = generate_signals(bars, fast=3, slow=10)
    rsi_points = rsi_series(bars, period=14)

    raw_buys = [s for s in signals if s.signal == "BUY"]
    assert raw_buys, "expected the sharp rise to produce a raw BUY crossover"

    confirmed = confirm_with_rsi(signals, rsi_points, overbought=70.0, oversold=30.0)
    assert len(confirmed) == len(signals)

    buy_idx = next(i for i, s in enumerate(signals) if s.signal == "BUY")
    assert rsi_points[buy_idx].value is not None and rsi_points[buy_idx].value > 70.0, rsi_points[buy_idx]
    assert confirmed[buy_idx].signal == "HOLD", "overbought BUY must be demoted to HOLD, not passed through"

    # A flat run has no crossover and no RSI extreme -- everything stays
    # HOLD, confirmation should not manufacture a signal out of nothing.
    flat_signals = generate_signals(_bars([100.0] * 30), fast=3, slow=10)
    flat_rsi = rsi_series(_bars([100.0] * 30), period=14)
    flat_confirmed = confirm_with_rsi(flat_signals, flat_rsi)
    assert all(s.signal == "HOLD" for s in flat_confirmed), flat_confirmed

    try:
        confirm_with_rsi(signals, rsi_points, overbought=30.0, oversold=70.0)
        raise AssertionError("expected ValueError when oversold >= overbought")
    except ValueError:
        pass

    try:
        confirm_with_rsi(signals, rsi_points[:-1])
        raise AssertionError("expected ValueError for mismatched series lengths")
    except ValueError:
        pass

    return "RSI confirmation demotes an overbought BUY crossover to HOLD and leaves a flat, signal-free series untouched"


if __name__ == "__main__":
    raise SystemExit(run_self_test(_self_test))
