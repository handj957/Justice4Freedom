"""CSV-backed OHLCV storage: one file per (market, symbol, timeframe).

Layout: data/{market}/{symbol}/{timeframe}.csv
Writes are read-modify-write: merge new bars into existing ones, dedup by ts
(last value for a given ts wins -- a later fetch is assumed to be a
correction), then rewrite sorted ascending by ts. This keeps every file on
disk duplicate-free and time-ordered as an invariant, rather than something
callers have to remember to enforce.
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from data_pipeline.models import Bar, CSV_FIELDS, bar_to_row, row_to_bar
from data_pipeline.selfcheck_util import run_self_test

DEFAULT_DATA_DIR = Path(__file__).resolve().parent / "data"


def bar_path(market: str, symbol: str, timeframe: str, data_dir: Path = DEFAULT_DATA_DIR) -> Path:
    return data_dir / market / symbol / f"{timeframe}.csv"


def read_bars(market: str, symbol: str, timeframe: str, data_dir: Path = DEFAULT_DATA_DIR) -> list[Bar]:
    path = bar_path(market, symbol, timeframe, data_dir)
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        return [row_to_bar(market, symbol, timeframe, row) for row in reader]


def write_bars(bars: list[Bar], data_dir: Path = DEFAULT_DATA_DIR) -> int:
    """Merge-write bars, grouped by (market, symbol, timeframe). Returns total
    rows written across all touched files."""
    groups: dict[tuple[str, str, str], list[Bar]] = {}
    for b in bars:
        groups.setdefault((b.market, b.symbol, b.timeframe), []).append(b)

    total = 0
    for (market, symbol, timeframe), new_bars in groups.items():
        path = bar_path(market, symbol, timeframe, data_dir)
        path.parent.mkdir(parents=True, exist_ok=True)
        existing = read_bars(market, symbol, timeframe, data_dir)

        by_ts: dict[int, Bar] = {b.ts: b for b in existing}
        for b in new_bars:
            by_ts[b.ts] = b  # later write wins

        merged = sorted(by_ts.values(), key=lambda b: b.ts)
        with path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(CSV_FIELDS))
            writer.writeheader()
            for b in merged:
                writer.writerow(bar_to_row(b))
        total += len(merged)
    return total


def list_series(data_dir: Path = DEFAULT_DATA_DIR) -> list[tuple[str, str, str]]:
    """All (market, symbol, timeframe) series present on disk."""
    if not data_dir.exists():
        return []
    out = []
    for market_dir in sorted(p for p in data_dir.iterdir() if p.is_dir()):
        for symbol_dir in sorted(p for p in market_dir.iterdir() if p.is_dir()):
            for tf_file in sorted(symbol_dir.glob("*.csv")):
                out.append((market_dir.name, symbol_dir.name, tf_file.stem))
    return out


def _self_test() -> str:
    import shutil
    import tempfile

    tmp = Path(tempfile.mkdtemp(prefix="dp_storage_selftest_"))
    try:
        bars = [
            Bar("binance", "BTCUSDT", "1m", 60, 1, 2, 0.5, 1.5, 10),
            Bar("binance", "BTCUSDT", "1m", 120, 1.5, 2.5, 1.0, 2.0, 11),
        ]
        write_bars(bars, data_dir=tmp)
        # overwrite ts=60 with a corrected value, add ts=180
        corrected = [
            Bar("binance", "BTCUSDT", "1m", 60, 1, 3, 0.5, 2.9, 99),
            Bar("binance", "BTCUSDT", "1m", 180, 2.0, 2.1, 1.9, 2.0, 5),
        ]
        write_bars(corrected, data_dir=tmp)

        got = read_bars("binance", "BTCUSDT", "1m", data_dir=tmp)
        assert [b.ts for b in got] == [60, 120, 180], f"unexpected ts order: {[b.ts for b in got]}"
        assert got[0].close == 2.9, f"correction did not overwrite ts=60: {got[0]}"

        series = list_series(tmp)
        assert series == [("binance", "BTCUSDT", "1m")], f"unexpected series listing: {series}"
        return f"merge-write dedup + ordering OK ({len(got)} rows, 1 series)"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(run_self_test(_self_test))
