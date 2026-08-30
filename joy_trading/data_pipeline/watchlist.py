"""Watchlist-vs-data-store reconciliation.

Detects the two known defect patterns from the workflow audit:
  1. "Dead data": a symbol has data on disk but was removed from (or never
     added to) the watchlist, and its last bar is stale -- collection
     silently stopped and nobody noticed.
  2. "Lagging new symbol": a symbol was added to the watchlist but its
     earliest recorded bar starts well after it was added -- collection
     didn't pick it up immediately.

This module only reports; it never fetches, writes, or "fixes" data, and it
never substitutes a default (0 lag / not dead) when a lookup can't be
answered -- a symbol with literally no file on disk is reported as NO_DATA,
not as healthy.
"""
from __future__ import annotations

import json
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from data_pipeline.selfcheck_util import run_self_test
from data_pipeline.storage import DEFAULT_DATA_DIR, list_series, read_bars

DEFAULT_WATCHLIST_PATH = Path(__file__).resolve().parent / "config" / "watchlist.json"
BASE_TIMEFRAME = "1m"


@dataclass(frozen=True, slots=True)
class WatchEntry:
    market: str
    symbol: str
    added_at: int  # UTC epoch seconds


@dataclass(frozen=True, slots=True)
class Finding:
    market: str
    symbol: str
    status: str  # "DEAD" | "LAGGING" | "NO_DATA" | "OK"
    reason: str


def _parse_iso(s: str) -> int:
    return int(datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc).timestamp())


def load_watchlist(path: Path = DEFAULT_WATCHLIST_PATH) -> list[WatchEntry]:
    if not path.exists():
        return []
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [WatchEntry(e["market"], e["symbol"], _parse_iso(e["added_at"])) for e in raw]


def dead_symbols(
    watchlist: list[WatchEntry],
    data_dir: Path = DEFAULT_DATA_DIR,
    stale_after_days: int = 3,
    now: int | None = None,
) -> list[Finding]:
    if now is None:
        now = int(time.time())
    watched = {(e.market, e.symbol) for e in watchlist}
    stale_seconds = stale_after_days * 86400

    findings = []
    for market, symbol, timeframe in list_series(data_dir):
        if timeframe != BASE_TIMEFRAME or (market, symbol) in watched:
            continue
        bars = read_bars(market, symbol, timeframe, data_dir)
        if not bars:
            findings.append(Finding(market, symbol, "NO_DATA", f"{timeframe} file exists but has 0 rows"))
            continue
        last_ts = max(b.ts for b in bars)
        age_days = (now - last_ts) / 86400
        if now - last_ts > stale_seconds:
            findings.append(
                Finding(market, symbol, "DEAD", f"off watchlist, last bar {age_days:.1f}d old (>{stale_after_days}d)")
            )
    return findings


def lagging_new_symbols(
    watchlist: list[WatchEntry],
    data_dir: Path = DEFAULT_DATA_DIR,
    grace_hours: int = 24,
) -> list[Finding]:
    grace_seconds = grace_hours * 3600
    findings = []
    for entry in watchlist:
        bars = read_bars(entry.market, entry.symbol, BASE_TIMEFRAME, data_dir)
        if not bars:
            findings.append(
                Finding(entry.market, entry.symbol, "NO_DATA", f"on watchlist since {entry.added_at} but no {BASE_TIMEFRAME} file at all")
            )
            continue
        first_ts = min(b.ts for b in bars)
        delay = first_ts - entry.added_at
        if delay > grace_seconds:
            findings.append(
                Finding(
                    entry.market, entry.symbol, "LAGGING",
                    f"first bar {delay / 3600:.1f}h after being added (>{grace_hours}h grace)",
                )
            )
        else:
            findings.append(Finding(entry.market, entry.symbol, "OK", f"first bar within {grace_hours}h grace"))
    return findings


def _self_test() -> str:
    import shutil
    import tempfile

    from data_pipeline.models import Bar
    from data_pipeline.storage import write_bars

    tmp = Path(tempfile.mkdtemp(prefix="dp_watchlist_selftest_"))
    try:
        now = 10_000_000 - (10_000_000 % 86400)
        stale_after_days = 3

        # (a) dead: DOGEUSDT has data but is not in the watchlist, last bar is old
        write_bars([Bar("binance", "DOGEUSDT", "1m", now - 10 * 86400, 1, 1, 1, 1, 1)], data_dir=tmp)

        # (b) lagging: ADAUSDT was added at `now - 2d`, but data only starts at `now`
        # (c) control: BTCUSDT was added at `now - 2d` and data starts right away -> healthy
        write_bars([Bar("binance", "ADAUSDT", "1m", now, 1, 1, 1, 1, 1)], data_dir=tmp)
        write_bars([Bar("binance", "BTCUSDT", "1m", now - 2 * 86400, 1, 1, 1, 1, 1)], data_dir=tmp)

        watchlist = [
            WatchEntry("binance", "ADAUSDT", now - 2 * 86400),
            WatchEntry("binance", "BTCUSDT", now - 2 * 86400),
            WatchEntry("binance", "SOLUSDT", now - 2 * 86400),  # (d) no data at all
        ]

        dead = dead_symbols(watchlist, data_dir=tmp, stale_after_days=stale_after_days, now=now)
        assert len(dead) == 1 and dead[0].symbol == "DOGEUSDT" and dead[0].status == "DEAD", f"dead-symbol detection failed: {dead}"

        lagging = lagging_new_symbols(watchlist, data_dir=tmp, grace_hours=24)
        by_symbol = {f.symbol: f for f in lagging}
        assert by_symbol["ADAUSDT"].status == "LAGGING", f"lag not detected for ADAUSDT: {by_symbol['ADAUSDT']}"
        assert by_symbol["BTCUSDT"].status == "OK", f"healthy symbol incorrectly flagged: {by_symbol['BTCUSDT']}"
        assert by_symbol["SOLUSDT"].status == "NO_DATA", f"missing-data symbol must be NO_DATA, not defaulted: {by_symbol['SOLUSDT']}"

        return "dead-symbol, lagging-new-symbol, and no-data cases all correctly distinguished"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(run_self_test(_self_test))
