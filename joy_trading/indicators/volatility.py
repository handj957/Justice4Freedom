"""ATR and Bollinger Bands volatility indicators.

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
from indicators.moving_average import IndicatorPoint, sma


def true_range(bars: list[Bar]) -> list[float]:
    """TR[0] = high - low (no previous close to gap from). TR[i] for i > 0
    is the widest of the current range and either gap from the prior close."""
    out: list[float] = []
    prev_close: float | None = None
    for b in bars:
        if prev_close is None:
            out.append(b.high - b.low)
        else:
            out.append(max(b.high - b.low, abs(b.high - prev_close), abs(b.low - prev_close)))
        prev_close = b.close
    return out


def atr(bars: list[Bar], period: int = 14) -> list[float | None]:
    """Wilder's ATR: seeded with a plain average of the first `period` true
    ranges, then smoothed forward with Wilder's recursive average. None
    until the seed index."""
    if period < 1:
        raise ValueError("period must be >= 1")
    validate_series(bars)
    tr = true_range(bars)
    n = len(tr)
    out: list[float | None] = [None] * n
    if n < period:
        return out

    avg = sum(tr[:period]) / period
    out[period - 1] = avg
    for i in range(period, n):
        avg = (avg * (period - 1) + tr[i]) / period
        out[i] = avg
    return out


def atr_series(bars: list[Bar], period: int = 14) -> list[IndicatorPoint]:
    values = atr(bars, period)  # atr() validates the series itself
    return [IndicatorPoint(b.ts, v) for b, v in zip(bars, values)]


def _stddev(values: list[float]) -> float:
    """Population standard deviation (divide by N, not N-1) -- the
    convention used by Bollinger's original definition and most charting
    platforms' default Bollinger Band setting."""
    mean = sum(values) / len(values)
    variance = sum((v - mean) ** 2 for v in values) / len(values)
    return variance ** 0.5


@dataclass(frozen=True, slots=True)
class BollingerPoint:
    ts: int
    mid: float | None
    upper: float | None
    lower: float | None


def bollinger_bands(bars: list[Bar], period: int = 20, num_std: float = 2.0) -> list[BollingerPoint]:
    validate_series(bars)
    if period < 1:
        raise ValueError("period must be >= 1")
    closes = [b.close for b in bars]
    mid_series = sma(closes, period)

    out: list[BollingerPoint] = []
    for i, b in enumerate(bars):
        mid = mid_series[i]
        if mid is None:
            out.append(BollingerPoint(b.ts, None, None, None))
            continue
        window = closes[i - period + 1 : i + 1]
        std = _stddev(window)
        out.append(BollingerPoint(b.ts, mid, mid + num_std * std, mid - num_std * std))
    return out


def _self_test() -> str:
    # ATR: a perfectly flat OHLC series (open == high == low == close every
    # bar, no gaps) has zero true range everywhere, so ATR must be exactly
    # 0 once seeded -- not just "some small number".
    flat_bars = [Bar("binance", "BTCUSDT", "1m", 60 * (i + 1), 100.0, 100.0, 100.0, 100.0, 1.0) for i in range(20)]
    flat_atr = atr(flat_bars, period=14)
    assert all(v is None for v in flat_atr[:13]), flat_atr[:13]
    assert all(v == 0.0 for v in flat_atr[13:]), flat_atr

    # A single wide-range bar injected after a flat run must pull ATR up
    # from zero (Wilder smoothing reacts, doesn't ignore it).
    jump_bars = list(flat_bars)
    jump_bars.append(Bar("binance", "BTCUSDT", "1m", 60 * 21, 100.0, 150.0, 100.0, 150.0, 1.0))
    jump_atr = atr(jump_bars, period=14)
    assert jump_atr[-1] is not None and jump_atr[-1] > 0, f"expected ATR to react to a wide-range bar, got {jump_atr[-1]}"

    try:
        atr(flat_bars, 0)
        raise AssertionError("expected ValueError for period < 1")
    except ValueError:
        pass

    # Bollinger Bands: a flat series has zero std, so upper == mid == lower.
    bb_flat = bollinger_bands(flat_bars, period=5, num_std=2.0)
    defined = [p for p in bb_flat if p.mid is not None]
    assert defined, "expected some defined Bollinger points on a 20-bar series with period=5"
    assert all(p.upper == p.mid == p.lower for p in defined), defined

    # A known small window: closes [1,2,3,4,5], population std = sqrt(2),
    # mean = 3. Verify against the closed-form value rather than trusting
    # the implementation to check itself.
    known_bars = [
        Bar("binance", "BTCUSDT", "1m", 60 * (i + 1), c, c, c, c, 1.0)
        for i, c in enumerate([1.0, 2.0, 3.0, 4.0, 5.0])
    ]
    bb_known = bollinger_bands(known_bars, period=5, num_std=1.0)
    expected_std = 2.0 ** 0.5
    last = bb_known[-1]
    assert last.mid == 3.0, last
    assert abs(last.upper - (3.0 + expected_std)) < 1e-9, last
    assert abs(last.lower - (3.0 - expected_std)) < 1e-9, last

    return "ATR is 0 on a flat series and reacts to a range jump; Bollinger Bands match the closed-form std on a known window"


if __name__ == "__main__":
    raise SystemExit(run_self_test(_self_test))
