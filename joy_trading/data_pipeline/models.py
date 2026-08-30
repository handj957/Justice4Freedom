"""Bar data model and timeframe definitions shared across data_pipeline."""
from __future__ import annotations

from dataclasses import dataclass

# Canonical timeframe -> bucket length in seconds. All bucketing anchors to
# UTC epoch (ts % seconds), never to local time or first-bar-received, which
# is what caused the previously logged TF boundary drift.
TIMEFRAME_SECONDS: dict[str, int] = {
    "1m": 60,
    "5m": 300,
    "15m": 900,
    "1h": 3600,
    "4h": 14400,
    "1d": 86400,
}

RESAMPLE_TARGETS = ("5m", "15m", "1h", "4h", "1d")


@dataclass(frozen=True, slots=True)
class Bar:
    market: str
    symbol: str
    timeframe: str
    ts: int  # UTC epoch seconds, bucket start, must be aligned to TIMEFRAME_SECONDS[timeframe]
    open: float
    high: float
    low: float
    close: float
    volume: float

    def key(self) -> tuple[str, str, str, int]:
        return (self.market, self.symbol, self.timeframe, self.ts)


CSV_FIELDS = ("ts", "open", "high", "low", "close", "volume")


def bar_to_row(bar: Bar) -> dict:
    return {
        "ts": bar.ts,
        "open": bar.open,
        "high": bar.high,
        "low": bar.low,
        "close": bar.close,
        "volume": bar.volume,
    }


def row_to_bar(market: str, symbol: str, timeframe: str, row: dict) -> Bar:
    return Bar(
        market=market,
        symbol=symbol,
        timeframe=timeframe,
        ts=int(row["ts"]),
        open=float(row["open"]),
        high=float(row["high"]),
        low=float(row["low"]),
        close=float(row["close"]),
        volume=float(row["volume"]),
    )


def _self_test() -> str:
    bar = Bar("binance", "BTCUSDT", "1m", 60, 1.0, 2.0, 0.5, 1.5, 10.0)
    row = bar_to_row(bar)
    roundtrip = row_to_bar(bar.market, bar.symbol, bar.timeframe, row)
    assert roundtrip == bar, f"row roundtrip changed the bar: {bar} -> {row} -> {roundtrip}"
    assert set(TIMEFRAME_SECONDS) == {"1m", "5m", "15m", "1h", "4h", "1d"}, TIMEFRAME_SECONDS
    assert TIMEFRAME_SECONDS["1d"] == 86400, TIMEFRAME_SECONDS
    return "Bar row roundtrip + timeframe table OK"


if __name__ == "__main__":
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from data_pipeline.selfcheck_util import run_self_test

    raise SystemExit(run_self_test(_self_test))
