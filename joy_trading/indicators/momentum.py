"""RSI and MACD momentum indicators.

Pure calculation over a single (market, symbol, timeframe) series of
data_pipeline Bars, already sorted ascending by ts -- see
indicators/_common.py::validate_series for the shared ordering contract.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from data_pipeline.models import Bar
from data_pipeline.selfcheck_util import run_self_test
from indicators._common import validate_series
from indicators.moving_average import IndicatorPoint, ema


def rsi(values: list[float], period: int = 14) -> list[float | None]:
    """Wilder's RSI. Seeded with a plain average of the first `period` gains
    and losses, then smoothed forward with Wilder's recursive average
    (equivalent to an EMA with alpha = 1/period). None until the seed index.

    avg_loss == 0 (all gains in the window) -> RSI = 100.
    avg_gain == 0 and avg_loss == 0 (no movement at all in the window) ->
    RSI = 50, by convention: RS is 0/0 (undefined), and a flat market is
    neither overbought nor oversold.
    """
    if period < 1:
        raise ValueError("period must be >= 1")
    n = len(values)
    out: list[float | None] = [None] * n
    if n <= period:
        return out

    gains = [max(values[i] - values[i - 1], 0.0) for i in range(1, n)]
    losses = [max(values[i - 1] - values[i], 0.0) for i in range(1, n)]

    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    out[period] = _rsi_from_averages(avg_gain, avg_loss)

    for i in range(period, len(gains)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
        out[i + 1] = _rsi_from_averages(avg_gain, avg_loss)

    return out


def _rsi_from_averages(avg_gain: float, avg_loss: float) -> float:
    if avg_gain == 0.0 and avg_loss == 0.0:
        return 50.0
    if avg_loss == 0.0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100.0 - 100.0 / (1.0 + rs)


def rsi_series(bars: list[Bar], period: int = 14) -> list[IndicatorPoint]:
    validate_series(bars)
    values = rsi([b.close for b in bars], period)
    return [IndicatorPoint(b.ts, v) for b, v in zip(bars, values)]


@dataclass(frozen=True, slots=True)
class MacdPoint:
    ts: int
    macd: float | None
    signal: float | None
    histogram: float | None


def macd(
    values: list[float], fast: int = 12, slow: int = 26, signal_period: int = 9
) -> list[MacdPoint]:
    if fast >= slow:
        raise ValueError(f"fast period ({fast}) must be < slow period ({slow})")

    ema_fast = ema(values, fast)
    ema_slow = ema(values, slow)
    macd_line: list[float | None] = [
        (f - s) if f is not None and s is not None else None
        for f, s in zip(ema_fast, ema_slow)
    ]

    # The signal line is an EMA of the MACD line, but ema() only accepts a
    # dense float series -- feed it just the defined (non-None) tail and
    # map the result back onto the original, None-padded index range so
    # the signal line's own warm-up period is not silently skipped.
    first_defined = next((i for i, v in enumerate(macd_line) if v is not None), None)
    signal_line: list[float | None] = [None] * len(values)
    if first_defined is not None:
        dense = [v for v in macd_line[first_defined:]]  # all non-None from here on
        signal_dense = ema(dense, signal_period)
        for offset, v in enumerate(signal_dense):
            signal_line[first_defined + offset] = v

    return [
        MacdPoint(
            ts=0,  # placeholder, overwritten by macd_series with real bar ts
            macd=macd_line[i],
            signal=signal_line[i],
            histogram=(macd_line[i] - signal_line[i]) if macd_line[i] is not None and signal_line[i] is not None else None,
        )
        for i in range(len(values))
    ]


def macd_series(
    bars: list[Bar], fast: int = 12, slow: int = 26, signal_period: int = 9
) -> list[MacdPoint]:
    validate_series(bars)
    points = macd([b.close for b in bars], fast, slow, signal_period)
    return [MacdPoint(b.ts, p.macd, p.signal, p.histogram) for b, p in zip(bars, points)]


def _self_test() -> str:
    # RSI: a run of strictly increasing closes has zero losses in every
    # window, so RSI must be exactly 100 once seeded; a strictly decreasing
    # run must be exactly 0; a flat run must be exactly 50.
    rising = [100.0 + i for i in range(20)]
    falling = [100.0 - i for i in range(20)]
    flat = [100.0] * 20

    rising_rsi = rsi(rising, period=14)
    falling_rsi = rsi(falling, period=14)
    flat_rsi = rsi(flat, period=14)

    assert all(v is None for v in rising_rsi[:14]), rising_rsi[:14]
    assert all(v == 100.0 for v in rising_rsi[14:]), rising_rsi
    assert all(v == 0.0 for v in falling_rsi[14:]), falling_rsi
    assert all(v == 50.0 for v in flat_rsi[14:]), flat_rsi

    try:
        rsi([1.0, 2.0], 0)
        raise AssertionError("expected ValueError for period < 1")
    except ValueError:
        pass

    # MACD: on a steady uptrend the fast EMA stays above the slow EMA once
    # both are seeded, so the MACD line must be positive throughout its
    # defined range, and the histogram/signal must both be defined once
    # the signal line's own warm-up (signal_period beyond slow's seed) has
    # elapsed.
    trend = [100.0 + 0.5 * i for i in range(60)]
    bars = [Bar("binance", "BTCUSDT", "1m", 60 * (i + 1), c, c, c, c, 1.0) for i, c in enumerate(trend)]
    macd_pts = macd_series(bars, fast=5, slow=10, signal_period=3)
    assert len(macd_pts) == len(bars)
    defined_macd = [p for p in macd_pts if p.macd is not None]
    assert defined_macd, "expected some defined MACD values on a 60-bar series with slow=10"
    assert all(p.macd > 0 for p in defined_macd), "steady uptrend must yield a positive MACD line"
    defined_hist = [p for p in macd_pts if p.histogram is not None]
    assert defined_hist, "expected the signal line to warm up and produce a histogram"
    assert defined_hist[0].ts != 0, "real bar ts must be preserved, not the placeholder"

    try:
        macd_series(bars, fast=10, slow=5)
        raise AssertionError("expected ValueError when fast >= slow")
    except ValueError:
        pass

    return "RSI pins to 100/0/50 on monotonic/flat series; MACD stays positive on a steady uptrend"


if __name__ == "__main__":
    raise SystemExit(run_self_test(_self_test))
