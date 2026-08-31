"""Shared validation helper for indicators/ modules.

Not registered in tools/selfcheck.py MODULES -- this is internal validation
infrastructure, not a computation with its own pass/fail behavior to
diagnose (the same reasoning that keeps data_pipeline/selfcheck_util.py out
of MODULES).
"""
from __future__ import annotations

from data_pipeline.models import Bar


def validate_series(bars: list[Bar]) -> None:
    """Raise ValueError unless bars is a single (market, symbol, timeframe)
    series, strictly sorted ascending by ts. Indicators are pure calculations
    over an already-correct series -- they do not sort or dedupe, so a
    caller's ordering bug surfaces here rather than being silently absorbed
    (same contract as strategy/sma_cross.py::generate_signals)."""
    if not bars:
        return
    market, symbol, timeframe = bars[0].market, bars[0].symbol, bars[0].timeframe
    for i, b in enumerate(bars):
        if (b.market, b.symbol, b.timeframe) != (market, symbol, timeframe):
            raise ValueError("indicator input must be a single (market, symbol, timeframe) series")
        if i > 0 and b.ts <= bars[i - 1].ts:
            raise ValueError(f"bars must be strictly sorted ascending by ts, got {bars[i-1].ts} then {b.ts}")
