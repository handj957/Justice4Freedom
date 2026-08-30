"""Order intent construction -- DRY-RUN ONLY.

This module builds and validates a fully-specified OrderIntent from a
strategy Signal and a risk SizingResult. It does not import `requests`,
does not hold or accept API keys, and has no function that calls any
exchange. There is deliberately no `submit()` here. Turning an OrderIntent
into a real order is a separate concern this module does not implement --
producing one is not authorization to place it.

An OrderIntent is only built for BUY/SELL signals with size > 0; HOLD (or
any signal that fails the risk check) yields no intent at all rather than
an intent with a zeroed/placeholder size, matching this project's rule of
never substituting a default for a check that didn't pass.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from data_pipeline.selfcheck_util import run_self_test
from risk.position_sizing import RiskLimitExceeded, SizingResult, check_exposure
from strategy.sma_cross import Signal


@dataclass(frozen=True, slots=True)
class OrderIntent:
    market: str
    symbol: str
    side: str  # "BUY" | "SELL"
    units: float
    notional: float
    reference_ts: int
    dry_run: bool = True


def build_order_intent(
    market: str,
    symbol: str,
    signal: Signal,
    sizing: SizingResult,
    current_notional: float,
    equity: float,
    max_exposure_pct: float,
) -> OrderIntent | None:
    if signal.signal not in ("BUY", "SELL"):
        return None
    if sizing.units <= 0:
        raise ValueError(f"sizing.units must be > 0 to build an order intent, got {sizing.units}")

    # Propagates RiskLimitExceeded to the caller rather than catching it --
    # a blocked order is the caller's decision to handle, not this
    # function's to silently drop or clamp.
    check_exposure(current_notional, sizing.notional, equity, max_exposure_pct)

    return OrderIntent(
        market=market,
        symbol=symbol,
        side=signal.signal,
        units=sizing.units,
        notional=sizing.notional,
        reference_ts=signal.ts,
    )


def _self_test() -> str:
    sizing = SizingResult(units=20.0, risk_amount=100.0, notional=2000.0)

    buy_signal = Signal(ts=60, signal="BUY", fast_sma=11.0, slow_sma=10.0)
    intent = build_order_intent("binance", "BTCUSDT", buy_signal, sizing, current_notional=0, equity=10_000, max_exposure_pct=0.5)
    assert intent is not None and intent.side == "BUY" and intent.dry_run is True, intent
    assert intent.units == 20.0 and intent.notional == 2000.0, intent

    hold_signal = Signal(ts=60, signal="HOLD", fast_sma=10.0, slow_sma=10.0)
    assert build_order_intent("binance", "BTCUSDT", hold_signal, sizing, 0, 10_000, 0.5) is None, "HOLD must yield no intent"

    try:
        build_order_intent("binance", "BTCUSDT", buy_signal, sizing, current_notional=9000, equity=10_000, max_exposure_pct=0.5)
        raise AssertionError("expected RiskLimitExceeded to propagate, not be swallowed")
    except RiskLimitExceeded:
        pass

    zero_sizing = SizingResult(units=0.0, risk_amount=0.0, notional=0.0)
    try:
        build_order_intent("binance", "BTCUSDT", buy_signal, zero_sizing, 0, 10_000, 0.5)
        raise AssertionError("expected ValueError for zero-size sizing")
    except ValueError:
        pass

    return "BUY/SELL build intents, HOLD yields none, risk-limit breach propagates rather than being swallowed"


if __name__ == "__main__":
    raise SystemExit(run_self_test(_self_test))
