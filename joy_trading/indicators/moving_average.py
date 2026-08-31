"""Simple and exponential moving averages.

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


@dataclass(frozen=True, slots=True)
class IndicatorPoint:
    ts: int
    value: float | None


def sma(values: list[float], period: int) -> list[float | None]:
    if period < 1:
        raise ValueError("period must be >= 1")
    out: list[float | None] = []
    window_sum = 0.0
    for i, v in enumerate(values):
        window_sum += v
        if i >= period:
            window_sum -= values[i - period]
        out.append(window_sum / period if i >= period - 1 else None)
    return out


def ema(values: list[float], period: int) -> list[float | None]:
    """Standard EMA: seeded with the SMA of the first `period` values, then
    smoothed forward with multiplier k = 2 / (period + 1). Undefined
    (None) before the seed index, same as sma()."""
    if period < 1:
        raise ValueError("period must be >= 1")
    seed = sma(values, period)
    out: list[float | None] = list(seed[: period - 1])
    if len(values) < period:
        return out
    k = 2.0 / (period + 1)
    prev = seed[period - 1]
    out.append(prev)
    for v in values[period:]:
        prev = v * k + prev * (1 - k)
        out.append(prev)
    return out


def sma_series(bars: list[Bar], period: int) -> list[IndicatorPoint]:
    validate_series(bars)
    values = sma([b.close for b in bars], period)
    return [IndicatorPoint(b.ts, v) for b, v in zip(bars, values)]


def ema_series(bars: list[Bar], period: int) -> list[IndicatorPoint]:
    validate_series(bars)
    values = ema([b.close for b in bars], period)
    return [IndicatorPoint(b.ts, v) for b, v in zip(bars, values)]


def _self_test() -> str:
    # Constant series: both SMA and EMA must converge to the constant once
    # the window fills, with no drift once seeded.
    flat = [100.0] * 20
    bars = [Bar("binance", "BTCUSDT", "1m", 60 * (i + 1), c, c, c, c, 1.0) for i, c in enumerate(flat)]
    sma_pts = sma_series(bars, period=5)
    ema_pts = ema_series(bars, period=5)
    assert all(p.value is None for p in sma_pts[:4]), sma_pts[:4]
    assert all(p.value == 100.0 for p in sma_pts[4:]), sma_pts
    assert all(p.value is None for p in ema_pts[:4]), ema_pts[:4]
    assert all(p.value == 100.0 for p in ema_pts[4:]), ema_pts

    # A single up-step: EMA must react on the very next bar (weighted
    # average pulled toward the new value) while a lagging SMA does not
    # yet fully reflect it within the window -- this is what distinguishes
    # EMA from SMA and is the actual behavior under test, not just "a
    # number came out".
    step = [10.0] * 10 + [20.0] * 10
    step_bars = [Bar("binance", "BTCUSDT", "1m", 60 * (i + 1), c, c, c, c, 1.0) for i, c in enumerate(step)]
    sma5 = sma([b.close for b in step_bars], 5)
    ema5 = ema([b.close for b in step_bars], 5)
    idx = 10  # first bar of the new regime
    assert sma5[idx] < ema5[idx], f"expected EMA to react faster than SMA to the step, got sma={sma5[idx]} ema={ema5[idx]}"
    # EMA only ever approaches a held constant asymptotically (each step
    # closes 2/(period+1) of the remaining gap), it never lands on it
    # exactly -- so check convergence, not equality.
    assert abs(ema5[-1] - 20.0) < 0.5, f"EMA should have nearly converged after 10 bars held at 20.0, got {ema5[-1]}"

    try:
        sma([1.0, 2.0], 0)
        raise AssertionError("expected ValueError for period < 1")
    except ValueError:
        pass

    return "SMA/EMA converge on constant series and EMA reacts faster than SMA to a step change"


if __name__ == "__main__":
    raise SystemExit(run_self_test(_self_test))
