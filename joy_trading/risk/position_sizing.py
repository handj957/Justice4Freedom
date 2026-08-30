"""Fixed-fractional position sizing and exposure-limit checks.

Pure calculation: given account equity, a per-trade risk budget, and the
distance from entry to stop-loss, computes how many units to buy so that a
stop-out loses exactly `risk_pct` of equity -- never more. Also checks a
proposed position against a max total-exposure limit before it's allowed.

Deliberately has no knowledge of any exchange, order type, or live price
feed -- it is a calculator, not a trader.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from data_pipeline.selfcheck_util import run_self_test


@dataclass(frozen=True, slots=True)
class SizingResult:
    units: float
    risk_amount: float
    notional: float


class RiskLimitExceeded(Exception):
    pass


def fixed_fractional_size(equity: float, risk_pct: float, entry_price: float, stop_price: float) -> SizingResult:
    if equity <= 0:
        raise ValueError(f"equity must be > 0, got {equity}")
    if not (0 < risk_pct <= 1):
        raise ValueError(f"risk_pct must be in (0, 1], got {risk_pct}")
    if entry_price <= 0 or stop_price <= 0:
        raise ValueError(f"entry_price/stop_price must be > 0, got entry={entry_price} stop={stop_price}")
    per_unit_risk = abs(entry_price - stop_price)
    if per_unit_risk == 0:
        raise ValueError("entry_price and stop_price must differ (zero-distance stop has undefined sizing)")

    risk_amount = equity * risk_pct
    units = risk_amount / per_unit_risk
    notional = units * entry_price
    return SizingResult(units=units, risk_amount=risk_amount, notional=notional)


def check_exposure(current_notional: float, new_notional: float, equity: float, max_exposure_pct: float) -> None:
    """Raises RiskLimitExceeded if adding new_notional would push total
    notional exposure past max_exposure_pct of equity. Returns None (does
    not clamp/adjust silently) when within limits."""
    if equity <= 0:
        raise ValueError(f"equity must be > 0, got {equity}")
    if not (0 < max_exposure_pct <= 1):
        raise ValueError(f"max_exposure_pct must be in (0, 1], got {max_exposure_pct}")
    total = current_notional + new_notional
    cap = equity * max_exposure_pct
    if total > cap:
        raise RiskLimitExceeded(
            f"proposed exposure {total:.2f} exceeds cap {cap:.2f} "
            f"({max_exposure_pct:.0%} of equity {equity:.2f}); current={current_notional:.2f}, new={new_notional:.2f}"
        )


def _self_test() -> str:
    # $10,000 equity, risk 1% per trade ($100), entry 100, stop 95 -> risk
    # per unit = 5 -> 100/5 = 20 units, notional = 2000.
    r = fixed_fractional_size(equity=10_000, risk_pct=0.01, entry_price=100, stop_price=95)
    assert abs(r.risk_amount - 100) < 1e-9, r
    assert abs(r.units - 20) < 1e-9, r
    assert abs(r.notional - 2000) < 1e-9, r

    for kwargs in [
        dict(equity=0, risk_pct=0.01, entry_price=100, stop_price=95),
        dict(equity=10_000, risk_pct=0, entry_price=100, stop_price=95),
        dict(equity=10_000, risk_pct=1.5, entry_price=100, stop_price=95),
        dict(equity=10_000, risk_pct=0.01, entry_price=100, stop_price=100),
    ]:
        try:
            fixed_fractional_size(**kwargs)
            raise AssertionError(f"expected ValueError for {kwargs}")
        except ValueError:
            pass

    # exposure within cap -> no exception
    check_exposure(current_notional=3000, new_notional=2000, equity=10_000, max_exposure_pct=0.6)  # total 5000 <= 6000

    # exposure over cap -> must raise, not silently clamp
    try:
        check_exposure(current_notional=5000, new_notional=2000, equity=10_000, max_exposure_pct=0.6)  # total 7000 > 6000
        raise AssertionError("expected RiskLimitExceeded")
    except RiskLimitExceeded:
        pass

    return "fixed-fractional sizing math + exposure cap enforcement both correct"


if __name__ == "__main__":
    raise SystemExit(run_self_test(_self_test))
