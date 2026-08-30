"""SMA crossover signal generation.

Pure calculation over a single (market, symbol, timeframe) series of
data_pipeline Bars, already sorted ascending by ts -- this module does not
sort or fetch data itself, so a caller's ordering bug surfaces here rather
than being silently masked.

Signal at each bar:
  BUY  -- fast SMA crosses from <= slow to > slow on this bar
  SELL -- fast SMA crosses from >= slow to < slow on this bar
  HOLD -- no cross, or not enough history yet for both SMAs
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from data_pipeline.models import Bar
from data_pipeline.selfcheck_util import run_self_test


@dataclass(frozen=True, slots=True)
class Signal:
    ts: int
    signal: str  # "BUY" | "SELL" | "HOLD"
    fast_sma: float | None
    slow_sma: float | None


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


def generate_signals(bars: list[Bar], fast: int = 10, slow: int = 30) -> list[Signal]:
    if fast >= slow:
        raise ValueError(f"fast period ({fast}) must be < slow period ({slow})")
    if not bars:
        return []

    market, symbol, timeframe = bars[0].market, bars[0].symbol, bars[0].timeframe
    for i, b in enumerate(bars):
        if (b.market, b.symbol, b.timeframe) != (market, symbol, timeframe):
            raise ValueError("generate_signals() input must be a single (market, symbol, timeframe) series")
        if i > 0 and b.ts <= bars[i - 1].ts:
            raise ValueError(f"bars must be strictly sorted ascending by ts, got {bars[i-1].ts} then {b.ts}")

    closes = [b.close for b in bars]
    fast_series = sma(closes, fast)
    slow_series = sma(closes, slow)

    out: list[Signal] = []
    prev_state: str | None = None  # "above" | "below" once both SMAs exist
    for i, b in enumerate(bars):
        f, s = fast_series[i], slow_series[i]
        if f is None or s is None:
            out.append(Signal(b.ts, "HOLD", f, s))
            continue
        state = "above" if f > s else "below"
        signal = "HOLD"
        if prev_state is not None and state != prev_state:
            signal = "BUY" if state == "above" else "SELL"
        out.append(Signal(b.ts, signal, f, s))
        prev_state = state
    return out


def _self_test() -> str:
    # Flat, then a genuine peak (rise then fall). A crossover strategy can
    # only ever SELL after having been established as "above" -- a pure
    # decline from a flat start never crosses because fast was never above
    # slow to begin with, it's simply a continuation. So this series is
    # flat -> rise (fast crosses above slow -> BUY) -> fall back down
    # (fast crosses below slow again -> SELL), which is the minimal shape
    # that actually exercises both directions.
    closes = [10, 10, 10, 10, 10, 11, 12, 13, 14, 15, 16, 17, 16, 15, 14, 13, 12, 11]
    bars = [
        Bar("binance", "BTCUSDT", "1m", 60 * (i + 1), c, c, c, c, 1.0)
        for i, c in enumerate(closes)
    ]
    signals = generate_signals(bars, fast=3, slow=5)
    assert len(signals) == len(bars)

    buys = [s for s in signals if s.signal == "BUY"]
    sells = [s for s in signals if s.signal == "SELL"]
    assert len(buys) == 1, f"expected exactly 1 BUY on the rise, got {len(buys)}: {signals}"
    assert len(sells) == 1, f"expected exactly 1 SELL on the subsequent fall, got {len(sells)}: {signals}"
    assert buys[0].ts < sells[0].ts, "BUY should precede SELL in this flat-rise-fall series"

    try:
        generate_signals(bars, fast=5, slow=3)
        raise AssertionError("expected ValueError when fast >= slow")
    except ValueError:
        pass

    return f"SMA cross detection correct on rising ({len(buys)} BUY) and falling (1 SELL) synthetic series"


if __name__ == "__main__":
    raise SystemExit(run_self_test(_self_test))
