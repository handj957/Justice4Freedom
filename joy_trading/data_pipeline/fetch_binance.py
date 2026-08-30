"""Read-only fetch of OHLCV klines from Binance's public REST API.

GET only, no API key, no order placement, no state mutation -- this is the
one module in the pipeline that touches the network. Per the diagnostic
isolation rule (docs/system/MODULE_REFACTOR_LOG.md ss6): network being
unreachable (proxy/region block, timeout, DNS failure) is an environment
condition, not a code defect, so it must SKIP rather than FAIL, and it must
never substitute an empty/zeroed bar list for a request that actually
failed -- callers get an exception, not a silently-empty result.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from data_pipeline.models import Bar, TIMEFRAME_SECONDS
from data_pipeline.selfcheck_util import SkipCheck, run_self_test

KLINES_URL = "https://api.binance.com/api/v3/klines"
REQUEST_TIMEOUT_SECONDS = 10

# Binance's interval strings differ from this pipeline's timeframe keys only
# in the 1d case is identical; kept explicit rather than assumed identical.
BINANCE_INTERVAL = {"1m": "1m", "5m": "5m", "15m": "15m", "1h": "1h", "4h": "4h", "1d": "1d"}


class FetchUnavailable(Exception):
    """Network/API could not be reached -- treat as SKIP, not FAIL."""


def fetch_klines(market: str, symbol: str, timeframe: str, limit: int = 5) -> list[Bar]:
    if timeframe not in BINANCE_INTERVAL:
        raise ValueError(f"unsupported timeframe {timeframe!r}")
    try:
        resp = requests.get(
            KLINES_URL,
            params={"symbol": symbol, "interval": BINANCE_INTERVAL[timeframe], "limit": limit},
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
    except requests.RequestException as e:
        raise FetchUnavailable(f"network error calling Binance klines: {e}") from e

    if resp.status_code != 200:
        # Binance returns 451 for region-blocked requests, 429/418 for rate
        # limiting -- all environment conditions, not a pipeline code defect.
        raise FetchUnavailable(f"Binance klines returned HTTP {resp.status_code}: {resp.text[:200]}")

    try:
        raw = resp.json()
    except ValueError as e:
        raise FetchUnavailable(f"Binance klines returned non-JSON body: {e}") from e

    tf_seconds = TIMEFRAME_SECONDS[timeframe]
    bars = []
    for row in raw:
        open_ms = row[0]
        ts = open_ms // 1000
        if ts % tf_seconds != 0:
            raise FetchUnavailable(f"Binance open time {ts} not aligned to {timeframe} bucket -- refusing to persist")
        bars.append(
            Bar(
                market=market,
                symbol=symbol,
                timeframe=timeframe,
                ts=ts,
                open=float(row[1]),
                high=float(row[2]),
                low=float(row[3]),
                close=float(row[4]),
                volume=float(row[5]),
            )
        )
    return bars


def _self_test() -> str:
    try:
        bars = fetch_klines("binance", "BTCUSDT", "1m", limit=5)
    except FetchUnavailable as e:
        raise SkipCheck(f"live network check to Binance unavailable in this environment: {e}") from e

    assert len(bars) == 5, f"expected 5 bars, got {len(bars)}"
    now = int(time.time())
    for b in bars:
        assert b.ts <= now, f"fetched bar has future ts {b.ts} (now={now})"
        assert b.ts % 60 == 0, f"fetched bar ts {b.ts} not 1m-aligned"
    tss = [b.ts for b in bars]
    assert tss == sorted(tss), f"fetched bars not in ascending ts order: {tss}"
    return f"live fetch OK, {len(bars)} 1m bars validated"


if __name__ == "__main__":
    raise SystemExit(run_self_test(_self_test))
