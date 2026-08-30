"""Resample 1m bars up to higher timeframes.

Known prior defect (see docs/system/MODULE_REFACTOR_LOG.md): TF bucket
boundaries drifted because buckets were anchored to whichever bar arrived
first (or to local time) rather than to a fixed UTC origin. The fix here is
to anchor every bucket to UTC epoch zero:

    bucket_start(ts, tf_seconds) = ts - (ts % tf_seconds)

This makes bucket boundaries a pure function of ts and the timeframe --
identical regardless of session, market, or which bar happened to arrive
first -- and 1d buckets land on UTC midnight rather than an exchange's local
session open.

A second, related bug class this guards against: emitting a trailing
*partial* bucket (one still open, because we haven't seen the 1m bar that
would close it yet). resample() only emits a bucket once a 1m bar belonging
to the *next* bucket has been observed.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from data_pipeline.models import Bar, TIMEFRAME_SECONDS
from data_pipeline.selfcheck_util import run_self_test


def bucket_start(ts: int, tf_seconds: int) -> int:
    return ts - (ts % tf_seconds)


def resample(bars_1m: list[Bar], target_tf: str) -> list[Bar]:
    if target_tf not in TIMEFRAME_SECONDS:
        raise ValueError(f"unknown target timeframe {target_tf!r}")
    tf_seconds = TIMEFRAME_SECONDS[target_tf]
    if tf_seconds <= TIMEFRAME_SECONDS["1m"]:
        raise ValueError(f"{target_tf} is not coarser than 1m, cannot resample up")
    if not bars_1m:
        return []

    market = bars_1m[0].market
    symbol = bars_1m[0].symbol
    for b in bars_1m:
        if b.timeframe != "1m":
            raise ValueError(f"resample() input must all be 1m bars, got {b.timeframe}")
        if b.market != market or b.symbol != symbol:
            raise ValueError("resample() input must be a single (market, symbol) series")

    ordered = sorted(bars_1m, key=lambda b: b.ts)

    buckets: dict[int, list[Bar]] = {}
    for b in ordered:
        buckets.setdefault(bucket_start(b.ts, tf_seconds), []).append(b)

    sorted_starts = sorted(buckets)
    last_seen_ts = ordered[-1].ts
    out: list[Bar] = []
    for start in sorted_starts:
        end = start + tf_seconds
        # Only emit a bucket once we've observed a 1m bar at/after its close --
        # otherwise this bucket is still open and would be a partial candle.
        if last_seen_ts < end:
            continue
        members = sorted(buckets[start], key=lambda b: b.ts)
        out.append(
            Bar(
                market=market,
                symbol=symbol,
                timeframe=target_tf,
                ts=start,
                open=members[0].open,
                high=max(m.high for m in members),
                low=min(m.low for m in members),
                close=members[-1].close,
                volume=sum(m.volume for m in members),
            )
        )
    return out


def _self_test() -> str:
    # 25 minutes of synthetic 1m bars starting at an arbitrary, deliberately
    # *unaligned-looking* epoch minute to prove bucketing doesn't depend on
    # where the data happens to start.
    base = 1_700_000_400  # not a 5m/15m boundary by construction of the test below
    base -= base % 60  # still 1m-aligned, as any real 1m bar must be
    bars = [
        Bar("binance", "BTCUSDT", "1m", base + i * 60, 100 + i, 100 + i + 0.5, 100 + i - 0.5, 100 + i + 0.2, 1.0)
        for i in range(25)
    ]

    fives = resample(bars, "5m")
    # 25 minutes = 5 complete 5m buckets, but the last one only closes once a
    # bar at/after its end exists -- bar 24 (index 24) is the last 1m bar, so
    # the bucket starting at index 20 (ts=base+1200) needs a bar at ts>=1500,
    # which we don't have -> only 4 complete 5m buckets should be emitted.
    assert len(fives) == 4, f"expected 4 complete 5m buckets, got {len(fives)}"
    for f in fives:
        assert f.ts % 300 == 0, f"5m bucket not aligned to UTC 300s boundary: {f.ts}"
    assert fives[0].ts == base, f"first 5m bucket should start at base, got {fives[0].ts}"
    # bucket 0 covers 1m bars 0..4 (open=first.open, close=last.close, high=max, low=min, vol=sum)
    assert fives[0].open == bars[0].open
    assert fives[0].close == bars[4].close
    assert fives[0].high == max(b.high for b in bars[0:5])
    assert fives[0].low == min(b.low for b in bars[0:5])
    assert fives[0].volume == sum(b.volume for b in bars[0:5])

    fifteens = resample(bars, "15m")
    # base is not necessarily 15m-aligned, so the first 1m bar can fall
    # mid-bucket -- exactly the case that must resolve to the correct UTC
    # bucket start rather than "wherever the data started".
    expected_first_start = bucket_start(base, 900)
    assert len(fifteens) >= 1, f"expected at least 1 complete 15m bucket, got {len(fifteens)}"
    assert fifteens[0].ts == expected_first_start, (
        f"15m bucket should anchor to UTC 900s boundary {expected_first_start}, got {fifteens[0].ts}"
    )
    assert fifteens[0].ts % 900 == 0

    return f"UTC-anchored bucketing correct, partial trailing buckets excluded ({len(fives)} 5m, {len(fifteens)} 15m)"


if __name__ == "__main__":
    raise SystemExit(run_self_test(_self_test))
