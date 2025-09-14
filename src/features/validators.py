from __future__ import annotations

from typing import Dict, Iterable, List


LEAK_PATTERNS = ("_tplus", "_future", "_lead")


def assert_no_leakage(rows: Iterable[Dict]):
    """
    Simple heuristic validator that asserts no key indicating future leakage exists.
    Intended for daily feature rows (dicts keyed by column names).

    Raises AssertionError if a suspected leakage column is found.
    """
    for idx, row in enumerate(rows):
        leaking_cols: List[str] = [k for k in row.keys() if any(p in k for p in LEAK_PATTERNS)]
        if leaking_cols:
            raise AssertionError(f"Leakage detected at row {idx}: columns {leaking_cols}")
    return True

