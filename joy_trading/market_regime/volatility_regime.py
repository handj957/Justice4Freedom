"""Volatility regime classification.

Pure calculation over a single (market, symbol, timeframe) series of
data_pipeline Bars, already sorted ascending by ts -- see
indicators/_common.py::validate_series for the shared ordering contract.

Classifies each bar's volatility relative to its own recent history: current
ATR (indicators.volatility.atr) divided by a trailing SMA of ATR itself
("baseline"). A burst of wide-range bars pushes current ATR up faster than
the slower-moving baseline, so the ratio rises above 1 during the burst and
falls below 1 once the market has been calm for longer than the baseline
window remembers.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from data_pipeline.models import Bar
from data_pipeline.selfcheck_util import run_self_test
from indicators._common import validate_series
from indicators.moving_average import sma
from indicators.volatility import atr


@dataclass(frozen=True, slots=True)
class VolatilityRegimePoint:
    ts: int
    regime: str  # "LOW" | "NORMAL" | "HIGH" | "UNKNOWN"
    ratio: float | None  # current ATR / baseline ATR; None while either is undefined


def classify_volatility(
    bars: list[Bar],
    atr_period: int = 14,
    baseline_period: int = 50,
    low_threshold: float = 0.7,
    high_threshold: float = 1.3,
) -> list[VolatilityRegimePoint]:
    if low_threshold <= 0 or high_threshold <= low_threshold:
        raise ValueError(f"require 0 < low_threshold < high_threshold, got low={low_threshold} high={high_threshold}")
    validate_series(bars)

    atr_values = atr(bars, atr_period)
    # ATR itself carries a leading run of None (its own warm-up). The
    # baseline is a plain SMA of the *defined* ATR values -- feeding None
    # into sma() would break its running-sum arithmetic, so the dense
    # (non-None) tail is extracted and the baseline mapped back onto the
    # original index range, the same technique momentum.macd() uses for
    # its signal line.
    defined_start = next((i for i, v in enumerate(atr_values) if v is not None), None)
    baseline: list[float | None] = [None] * len(bars)
    if defined_start is not None:
        dense = atr_values[defined_start:]
        baseline_dense = sma(dense, baseline_period)
        for offset, v in enumerate(baseline_dense):
            baseline[defined_start + offset] = v

    out: list[VolatilityRegimePoint] = []
    for i, b in enumerate(bars):
        cur, base = atr_values[i], baseline[i]
        if cur is None or base is None or base == 0:
            out.append(VolatilityRegimePoint(b.ts, "UNKNOWN", None))
            continue
        ratio = cur / base
        if ratio < low_threshold:
            regime = "LOW"
        elif ratio > high_threshold:
            regime = "HIGH"
        else:
            regime = "NORMAL"
        out.append(VolatilityRegimePoint(b.ts, regime, ratio))
    return out


def _bars(ohlc: list[tuple[float, float, float, float]]) -> list[Bar]:
    return [
        Bar("binance", "BTCUSDT", "1m", 60 * (i + 1), o, h, l, c, 1.0)
        for i, (o, h, l, c) in enumerate(ohlc)
    ]


def _self_test() -> str:
    atr_period, baseline_period = 5, 10

    # Phase A: steady range=2 bars, long enough for both ATR and its
    # baseline to settle near 2.0 (ratio near 1.0, NORMAL).
    calm = [(100.0, 101.0, 99.0, 100.0)] * 40
    # Phase B: a burst of much wider range=20 bars. Wilder's ATR reacts
    # within a handful of bars; the baseline (a plain SMA of the last 10
    # ATR values) lags because it still averages in the calm-phase values.
    burst = [(100.0, 110.0, 90.0, 100.0)] * 10
    # Phase C: back to near-zero range. Note this ratio is inherently
    # mean-reverting (current ATR vs. its own trailing average), so LOW is
    # a transient state right after the drop, not a persistent one -- given
    # enough quiet bars the baseline chases current ATR back down and the
    # ratio climbs back toward 1.0 (NORMAL) even though nothing changed.
    # Keep this phase short enough to observe the transient, not the
    # reversion.
    quiet = [(100.0, 100.05, 99.95, 100.0)] * 15

    points = classify_volatility(_bars(calm + burst + quiet), atr_period, baseline_period)
    assert len(points) == len(calm) + len(burst) + len(quiet)

    calm_tail = points[len(calm) - 5 : len(calm)]
    assert all(p.regime == "NORMAL" for p in calm_tail), calm_tail

    burst_tail = points[len(calm) + len(burst) - 3 : len(calm) + len(burst)]
    assert all(p.regime == "HIGH" for p in burst_tail), burst_tail
    assert all(p.ratio is not None and p.ratio > 1.3 for p in burst_tail), burst_tail

    quiet_tail = points[-3:]
    assert all(p.regime == "LOW" for p in quiet_tail), quiet_tail
    assert all(p.ratio is not None and p.ratio < 0.7 for p in quiet_tail), quiet_tail

    assert all(p.regime == "UNKNOWN" for p in points[: atr_period - 1]), points[: atr_period - 1]

    try:
        classify_volatility(_bars(calm), low_threshold=1.0, high_threshold=1.0)
        raise AssertionError("expected ValueError when high_threshold <= low_threshold")
    except ValueError:
        pass

    return "volatility ratio settles to NORMAL in a steady range, spikes to HIGH on a range burst, and drops to LOW once the burst ages out of the baseline window"


if __name__ == "__main__":
    raise SystemExit(run_self_test(_self_test))
