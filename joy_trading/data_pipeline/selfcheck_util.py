"""Shared PASS/FAIL/SKIP exit protocol for standalone module self-tests.

Convention (see docs/system/TECH_DESIGN_SELFCHECK.md):
  exit 0 -> PASS   stdout: "PASS: <detail>"
  exit 1 -> FAIL   stderr: "FAIL: <reason>"   (code problem)
  exit 2 -> SKIP   stdout: "SKIP: <reason>"   (config/env problem, not a code defect)
Never exit 0 with a fabricated/default result when a check could not actually run.
"""
from __future__ import annotations

import sys


class SkipCheck(Exception):
    """Raise from a self_test() to indicate an environment/config precondition
    was not met (e.g. no network) -- distinct from a code defect (FAIL)."""


def run_self_test(fn) -> int:
    try:
        detail = fn()
    except SkipCheck as e:
        print(f"SKIP: {e}")
        return 2
    except AssertionError as e:
        print(f"FAIL: assertion failed: {e}", file=sys.stderr)
        return 1
    except Exception as e:  # noqa: BLE001 - self-test boundary, must not crash silently
        print(f"FAIL: unexpected error: {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    print(f"PASS: {detail}")
    return 0
