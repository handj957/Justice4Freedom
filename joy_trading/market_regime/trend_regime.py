"""Trend regime classification.

Pure calculation over a single (market, symbol, timeframe) series of
data_pipeline Bars, already sorted ascending by ts -- see
indicators/_common.py::validate_series for the shared ordering contract.

Classifies each bar as TREND_UP, TREND_DOWN, or RANGING from the normalized
spread between a fast and slow SMA of closes: spread_pct = (fast - slow) /
slow. A sustained directional move separates the two SMAs by more than
`threshold`; a flat or choppy market keeps them close together.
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


@dataclass(frozen=True, slots=True)
class TrendRegimePoint:
    ts: int
    regime: str  # "TREND_UP" | "TREND_DOWN" | "RANGING" | "UNKNOWN"
    spread_pct: float | None  # (fast_sma - slow_sma) / slow_sma; None while undefined


def classify_trend(
    bars: list[Bar],
    fast: int = 10,
    slow: int = 30,
    threshold: float = 0.01,
) -> list[TrendRegimePoint]:
    if fast >= slow:
        raise ValueError(f"fast period ({fast}) must be < slow period ({slow})")
    if threshold <= 0:
        raise ValueError(f"threshold must be > 0, got {threshold}")
    validate_series(bars)

    closes = [b.close for b in bars]
    fast_series = sma(closes, fast)
    slow_series = sma(closes, slow)

    out: list[TrendRegimePoint] = []
    for b, f, s in zip(bars, fast_series, slow_series):
        if f is None or s is None or s == 0:
            out.append(TrendRegimePoint(b.ts, "UNKNOWN", None))
            continue
        spread_pct = (f - s) / s
        if spread_pct > threshold:
            regime = "TREND_UP"
        elif spread_pct < -threshold:
            regime = "TREND_DOWN"
        else:
            regime = "RANGING"
        out.append(TrendRegimePoint(b.ts, regime, spread_pct))
    return out


def _bars(closes: list[float]) -> list[Bar]:
    return [Bar("binance", "BTCUSDT", "1m", 60 * (i + 1), c, c, c, c, 1.0) for i, c in enumerate(closes)]


def _self_test() -> str:
    fast, slow, threshold = 5, 15, 0.01

    rising = [100.0 * (1.01 ** i) for i in range(40)]  # steady 1%/bar compounding rise
    falling = [100.0 * (0.99 ** i) for i in range(40)]  # steady 1%/bar compounding fall
    flat = [100.0 + (1.0 if i % 2 == 0 else -1.0) for i in range(40)]  # tight chop, no net drift

    up_points = classify_trend(_bars(rising), fast, slow, threshold)
    down_points = classify_trend(_bars(falling), fast, slow, threshold)
    flat_points = classify_trend(_bars(flat), fast, slow, threshold)

    assert all(p.regime == "UNKNOWN" for p in up_points[: slow - 1]), up_points[: slow - 1]
    assert all(p.regime == "TREND_UP" for p in up_points[slow - 1 :]), up_points[slow - 1 :]
    assert all(p.regime == "TREND_DOWN" for p in down_points[slow - 1 :]), down_points[slow - 1 :]
    assert all(p.regime == "RANGING" for p in flat_points[slow - 1 :]), flat_points[slow - 1 :]

    assert up_points[-1].spread_pct > threshold, up_points[-1]
    assert down_points[-1].spread_pct < -threshold, down_points[-1]
    assert abs(flat_points[-1].spread_pct) < threshold, flat_points[-1]

    try:
        classify_trend(_bars(rising), fast=15, slow=5)
        raise AssertionError("expected ValueError when fast >= slow")
    except ValueError:
        pass

    try:
        classify_trend(_bars(rising), threshold=0)
        raise AssertionError("expected ValueError for threshold <= 0")
    except ValueError:
        pass

    return "SMA spread correctly classifies TREND_UP/TREND_DOWN on steady moves and RANGING on tight chop"


if __name__ == "__main__":
    raise SystemExit(run_self_test(_self_test))
