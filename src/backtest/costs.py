from __future__ import annotations

from typing import Dict


DEFAULT_COSTS = {
    "Best": {"slippage_bps": 5, "fee_bps": 1},
    "Base": {"slippage_bps": 10, "fee_bps": 2},
    "Conservative": {"slippage_bps": 20, "fee_bps": 4},
}


def total_cost_perc(scenario: str = "Base") -> float:
    cfg = DEFAULT_COSTS.get(scenario, DEFAULT_COSTS["Base"])
    return (cfg["slippage_bps"] + cfg["fee_bps"]) / 10000.0

