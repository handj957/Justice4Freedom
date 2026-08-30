"""Timestamp convention and validation.

Convention (binding for every series written by this pipeline):
  - ts is UTC epoch seconds (int), never local time, never milliseconds.
  - ts must be aligned to the bucket start of its timeframe: ts % TIMEFRAME_SECONDS[tf] == 0.
  - within a single (market, symbol, timeframe) series, ts must be strictly
    increasing -- no duplicate ts (that is a dedup-layer bug if it happens)
    and no out-of-order bars.
  - ts must not be in the future relative to the check time (a bar that
    hasn't closed yet must not be persisted as a closed bar).
"""
from __future__ import annotations

import sys
import time
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from data_pipeline.models import Bar, TIMEFRAME_SECONDS
from data_pipeline.selfcheck_util import run_self_test


@dataclass(frozen=True, slots=True)
class Violation:
    reason: str
    bar: Bar


def validate_timestamps(bars: list[Bar], now: int | None = None) -> list[Violation]:
    """bars must already be sorted ascending by ts for a single series; this
    function does not sort them, since silently reordering would mask an
    upstream ordering bug."""
    if now is None:
        now = int(time.time())

    violations: list[Violation] = []
    prev_ts: int | None = None
    for bar in bars:
        tf_seconds = TIMEFRAME_SECONDS.get(bar.timeframe)
        if tf_seconds is None:
            violations.append(Violation(f"unknown timeframe {bar.timeframe!r}", bar))
            continue
        if bar.ts % tf_seconds != 0:
            violations.append(Violation(f"ts {bar.ts} not aligned to {bar.timeframe} bucket ({tf_seconds}s)", bar))
        if bar.ts > now:
            violations.append(Violation(f"ts {bar.ts} is in the future (now={now})", bar))
        if prev_ts is not None:
            if bar.ts == prev_ts:
                violations.append(Violation(f"duplicate ts {bar.ts}", bar))
            elif bar.ts < prev_ts:
                violations.append(Violation(f"out-of-order ts {bar.ts} follows {prev_ts}", bar))
        prev_ts = bar.ts
    return violations


def _self_test() -> str:
    now = 10_000_000 - (10_000_000 % 60)  # keep `now` 1m-aligned so the future case isolates one violation

    valid = [
        Bar("binance", "BTCUSDT", "1m", 60, 1, 1, 1, 1, 1),
        Bar("binance", "BTCUSDT", "1m", 120, 1, 1, 1, 1, 1),
        Bar("binance", "BTCUSDT", "1m", 180, 1, 1, 1, 1, 1),
    ]
    v = validate_timestamps(valid, now=now)
    assert v == [], f"expected no violations on valid series, got {v}"

    misaligned = [Bar("binance", "BTCUSDT", "5m", 61, 1, 1, 1, 1, 1)]
    v = validate_timestamps(misaligned, now=now)
    assert len(v) == 1 and "not aligned" in v[0].reason, f"misalignment not detected: {v}"

    future = [Bar("binance", "BTCUSDT", "1m", now + 3600, 1, 1, 1, 1, 1)]
    v = validate_timestamps(future, now=now)
    assert len(v) == 1 and "future" in v[0].reason, f"future ts not detected: {v}"

    dup = [
        Bar("binance", "BTCUSDT", "1m", 60, 1, 1, 1, 1, 1),
        Bar("binance", "BTCUSDT", "1m", 60, 1, 1, 1, 1, 1),
    ]
    v = validate_timestamps(dup, now=now)
    assert len(v) == 1 and "duplicate" in v[0].reason, f"duplicate ts not detected: {v}"

    out_of_order = [
        Bar("binance", "BTCUSDT", "1m", 120, 1, 1, 1, 1, 1),
        Bar("binance", "BTCUSDT", "1m", 60, 1, 1, 1, 1, 1),
    ]
    v = validate_timestamps(out_of_order, now=now)
    assert len(v) == 1 and "out-of-order" in v[0].reason, f"out-of-order not detected: {v}"

    return "alignment/future/duplicate/out-of-order rules all correctly triggered"


if __name__ == "__main__":
    raise SystemExit(run_self_test(_self_test))
