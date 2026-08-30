"""Duplicate detection/removal, in-memory and across the whole data store.

Pass criterion (MODULE_MAP_2026-08-30.md ch.4): 0 duplicates across every
market x timeframe series on disk. cross_scan_duplicates() is the read-only
check that verifies this; dedup_bars() is the in-memory fix applied before
a write (storage.write_bars() also merge-dedups on write, so this is a
belt-and-suspenders check for data that predates that guarantee or arrives
from another path).
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from data_pipeline.models import Bar
from data_pipeline.selfcheck_util import run_self_test
from data_pipeline.storage import DEFAULT_DATA_DIR, list_series, read_bars


def dedup_bars(bars: list[Bar]) -> tuple[list[Bar], int]:
    """Keep the last occurrence for each (market, symbol, timeframe, ts),
    sorted ascending by ts. Returns (clean_bars, removed_count)."""
    by_key: dict[tuple[str, str, str, int], Bar] = {}
    for b in bars:
        by_key[b.key()] = b
    removed = len(bars) - len(by_key)
    clean = sorted(by_key.values(), key=lambda b: (b.market, b.symbol, b.timeframe, b.ts))
    return clean, removed


def cross_scan_duplicates(data_dir: Path = DEFAULT_DATA_DIR) -> dict[tuple[str, str, str], int]:
    """Scan every series on disk; return {(market,symbol,timeframe): dup_count}
    for series that have duplicate ts values. Empty dict == pass criterion met.
    Read-only: does not modify any file."""
    result: dict[tuple[str, str, str], int] = {}
    for market, symbol, timeframe in list_series(data_dir):
        bars = read_bars(market, symbol, timeframe, data_dir)
        counts = Counter(b.ts for b in bars)
        dup_count = sum(c - 1 for c in counts.values() if c > 1)
        if dup_count > 0:
            result[(market, symbol, timeframe)] = dup_count
    return result


def _self_test() -> str:
    bars = [
        Bar("binance", "BTCUSDT", "1m", 60, 1, 1, 1, 1, 1),
        Bar("binance", "BTCUSDT", "1m", 60, 1, 1, 1, 2, 1),  # dup, later wins
        Bar("binance", "BTCUSDT", "1m", 120, 1, 1, 1, 1, 1),
        Bar("binance", "ETHUSDT", "5m", 300, 1, 1, 1, 1, 1),
        Bar("binance", "ETHUSDT", "5m", 300, 1, 1, 1, 9, 1),  # dup, later wins
    ]
    clean, removed = dedup_bars(bars)
    assert removed == 2, f"expected 2 duplicates removed, got {removed}"
    assert len(clean) == 3, f"expected 3 clean bars, got {len(clean)}"
    btc60 = next(b for b in clean if b.symbol == "BTCUSDT" and b.ts == 60)
    assert btc60.close == 2, f"dedup should keep the later occurrence, got close={btc60.close}"

    import shutil
    import tempfile

    from data_pipeline.storage import write_bars

    tmp = Path(tempfile.mkdtemp(prefix="dp_dedup_selftest_"))
    try:
        write_bars(bars, data_dir=tmp)  # storage.write_bars already dedups on write
        dups = cross_scan_duplicates(tmp)
        assert dups == {}, f"expected 0 duplicates post-write (write_bars dedups), got {dups}"

        # Force a raw duplicate onto disk, bypassing write_bars' merge, to
        # prove cross_scan_duplicates actually detects it rather than
        # trivially passing because nothing was ever duplicated.
        import csv

        from data_pipeline.storage import bar_path
        from data_pipeline.models import CSV_FIELDS, bar_to_row

        path = bar_path("binance", "BTCUSDT", "1m", tmp)
        rows = [bar_to_row(b) for b in [
            Bar("binance", "BTCUSDT", "1m", 60, 1, 1, 1, 1, 1),
            Bar("binance", "BTCUSDT", "1m", 60, 1, 1, 1, 2, 1),
            Bar("binance", "BTCUSDT", "1m", 120, 1, 1, 1, 1, 1),
        ]]
        with path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(CSV_FIELDS))
            writer.writeheader()
            writer.writerows(rows)

        dups = cross_scan_duplicates(tmp)
        assert dups == {("binance", "BTCUSDT", "1m"): 1}, f"expected 1 forced duplicate detected, got {dups}"
        return "dedup_bars + cross_scan_duplicates both correctly detect and report duplicates"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(run_self_test(_self_test))
