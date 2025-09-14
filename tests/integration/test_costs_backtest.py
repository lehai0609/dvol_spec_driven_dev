from __future__ import annotations

from src.backtest.dvol_futures import apply_guardrails, position_size, simulate_trades
from src.backtest.costs import total_cost_perc


def test_backtest_costs_and_guardrails_integration():
    # Two-day scenario with one positive and one negative realized change
    forecasts = [
        {"direction": "up", "omega": 0.8, "jump_proxy": 0.0},
        {"direction": "down", "omega": 0.5, "jump_proxy": 0.0},
    ]
    realized = [1.0, -0.5]  # index points

    # Base scenario P&L (no jump, base costs)
    res_base = simulate_trades(forecasts, realized, cost_scenario="Base", cap=1.0)
    assert "pnl_series" in res_base and len(res_base["pnl_series"]) == 2

    # Higher costs should reduce total P&L (all else equal)
    res_conservative = simulate_trades(
        forecasts, realized, cost_scenario="Conservative", cap=1.0
    )
    assert res_conservative["total_pnl"] <= res_base["total_pnl"]

    # Jump guardrail halves the size -> lowers magnitude of P&L
    forecasts_jump = [
        {"direction": "up", "omega": 0.8, "jump_proxy": 3.0},  # triggers reduction
        {"direction": "down", "omega": 0.5, "jump_proxy": 3.0},
    ]
    res_jump = simulate_trades(forecasts_jump, realized, cost_scenario="Base", cap=1.0)
    assert abs(res_jump["total_pnl"]) < abs(res_base["total_pnl"])

    # Sanity-check cost scalar
    assert 0 < total_cost_perc("Base") < total_cost_perc("Conservative")

