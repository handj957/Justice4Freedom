"""Whole-store integrity check: the actual pass criteria from
docs/system/MODULE_MAP_2026-08-30.md ch.4 -- 0 duplicates and 0 timestamp
rule violations across every market x timeframe series currently on disk.

This is read-only and inspects whatever data currently exists in
data_pipeline/data/. It deliberately does NOT report a false PASS when the
store is empty: in this environment fetch_binance.py cannot reach the
network (HTTP 451, region-restricted -- see its own self-test), so no real
data has been collected here, and "0 series, 0 violations" would look like
coverage it doesn't have. An empty store SKIPs with that reason spelled
out, rather than being reported as passing.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from data_pipeline.dedup import cross_scan_duplicates
from data_pipeline.selfcheck_util import SkipCheck, run_self_test
from data_pipeline.storage import DEFAULT_DATA_DIR, list_series, read_bars
from data_pipeline.timestamp_rules import validate_timestamps


def check_store(data_dir: Path = DEFAULT_DATA_DIR) -> str:
    series = list_series(data_dir)
    if not series:
        raise SkipCheck(
            "data store is empty (no market/symbol/timeframe files under data_pipeline/data/) -- "
            "nothing to scan; this is expected in this environment since fetch_binance is network-"
            "blocked here (see fetch_binance self-test), not a passing result"
        )

    dup_report = cross_scan_duplicates(data_dir)
    ts_violations: dict[tuple[str, str, str], int] = {}
    for market, symbol, timeframe in series:
        bars = read_bars(market, symbol, timeframe, data_dir)
        violations = validate_timestamps(bars)
        if violations:
            ts_violations[(market, symbol, timeframe)] = len(violations)

    if dup_report or ts_violations:
        raise AssertionError(
            f"{len(dup_report)} series with duplicates {dup_report}, "
            f"{len(ts_violations)} series with timestamp violations {ts_violations}"
        )
    return f"{len(series)} series scanned, 0 duplicates, 0 timestamp violations"


def _self_test() -> str:
    return check_store()


if __name__ == "__main__":
    raise SystemExit(run_self_test(_self_test))
