"""Read-only self-check runner. Run from joy_trading/:

    python -X utf8 -m tools.selfcheck

For each registered module: runs `python -m <module>` as an isolated
subprocess (a hang or crash in one module must never take down the run --
see docs/system/MODULE_REFACTOR_LOG.md ss6), enforced with a hard wall-clock
timeout per module, and classifies the result by exit code using the
PASS/FAIL/SKIP convention in docs/system/TECH_DESIGN_SELFCHECK.md:

    exit 0 -> PASS
    exit 2 -> SKIP  (environment/config precondition not met -- not a code defect)
    anything else (nonzero, timeout, crash) -> FAIL

Never orders, writes, or sends anything -- every registered module is
read-only by contract (each module docstring says so; fetch_binance.py is a
GET-only network read).
"""
from __future__ import annotations

import subprocess
import sys
import time

MODULE_TIMEOUT_SECONDS = 120

# name -> importable module path, run as `python -m <path>`
MODULES: dict[str, str] = {
    "strategy.sma_cross": "strategy.sma_cross",
    "risk.position_sizing": "risk.position_sizing",
    "execution.order_intent": "execution.order_intent",
    "data_pipeline.models": "data_pipeline.models",
    "data_pipeline.storage": "data_pipeline.storage",
    "data_pipeline.timestamp_rules": "data_pipeline.timestamp_rules",
    "data_pipeline.resample": "data_pipeline.resample",
    "data_pipeline.dedup": "data_pipeline.dedup",
    "data_pipeline.watchlist": "data_pipeline.watchlist",
    "data_pipeline.fetch_binance": "data_pipeline.fetch_binance",
    "data_pipeline.store_integrity": "data_pipeline.store_integrity",
    "indicators.moving_average": "indicators.moving_average",
    "indicators.momentum": "indicators.momentum",
    "indicators.volatility": "indicators.volatility",
    "market_regime.volatility_regime": "market_regime.volatility_regime",
    "market_regime.trend_regime": "market_regime.trend_regime",
    "strategy_core.rsi_confirmation": "strategy_core.rsi_confirmation",
    "strategy_core.regime_gate": "strategy_core.regime_gate",
}

SKIP_EXIT_CODE = 2


def run_one(module_path: str) -> tuple[str, str, float]:
    """Returns (status, detail_line, elapsed_seconds)."""
    start = time.monotonic()
    try:
        proc = subprocess.run(
            [sys.executable, "-m", module_path],
            capture_output=True,
            text=True,
            timeout=MODULE_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        elapsed = time.monotonic() - start
        return "FAIL", f"timed out after {MODULE_TIMEOUT_SECONDS}s", elapsed

    elapsed = time.monotonic() - start
    out = (proc.stdout or "").strip()
    err = (proc.stderr or "").strip()
    if proc.returncode == 0:
        return "PASS", out or "(no output)", elapsed
    if proc.returncode == SKIP_EXIT_CODE:
        return "SKIP", out or err or "(no reason given)", elapsed
    return "FAIL", err or out or f"exit code {proc.returncode}", elapsed


def main() -> int:
    results = []
    for name, module_path in MODULES.items():
        status, detail, elapsed = run_one(module_path)
        results.append((name, status, detail, elapsed))
        print(f"[{status:4s}] {name:32s} {elapsed:6.2f}s  {detail}")

    passed = sum(1 for _, s, _, _ in results if s == "PASS")
    skipped = sum(1 for _, s, _, _ in results if s == "SKIP")
    failed = sum(1 for _, s, _, _ in results if s == "FAIL")
    total_elapsed = sum(e for _, _, _, e in results)

    print(f"\n{len(results)} modules: {passed} PASS, {skipped} SKIP, {failed} FAIL  ({total_elapsed:.2f}s total)")
    if failed:
        print("FAILED modules:", ", ".join(n for n, s, _, _ in results if s == "FAIL"))
    if skipped:
        print("SKIPPED modules (environment/config, not code defects):", ", ".join(n for n, s, _, _ in results if s == "SKIP"))

    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
