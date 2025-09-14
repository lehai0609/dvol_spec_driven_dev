from __future__ import annotations

from typing import Dict, Iterable, List

from .costs import total_cost_perc


def position_size(direction: str, omega: float, cap: float = 1.0) -> float:
    size = 0.0
    if direction == "up":
        size = omega
    elif direction == "down":
        size = -omega
    return max(-cap, min(cap, size))


def apply_guardrails(
    size: float,
    jump_proxy: float = 0.0,
    jump_threshold: float = 2.0,
    funding_std_pctl: float = 0.0,
    funding_std_trigger: float = 0.90,
) -> float:
    """
    Reduce size under stress regimes. If both jump and funding stress trigger, no trade.
    """
    jump_flag = abs(jump_proxy) >= jump_threshold
    fund_flag = funding_std_pctl >= funding_std_trigger
    if jump_flag and fund_flag:
        return 0.0
    out = size
    if jump_flag:
        out *= 0.5
    if fund_flag:
        out *= 0.5
    return out


def simulate_trades(
    forecasts: Iterable[Dict],
    realized_dvol_changes: Iterable[float],
    cost_scenario: str = "Base",
    cap: float = 1.0,
    jump_threshold: float = 2.0,
    funding_std_trigger: float = 0.90,
    daily_stop_loss: float | None = None,
    kill_switch: bool = False,
) -> Dict:
    rets: List[float] = []
    positions: List[float] = []
    cost = total_cost_perc(cost_scenario)
    stopped = False
    for f, realized in zip(forecasts, realized_dvol_changes):
        if kill_switch or stopped:
            positions.append(0.0)
            rets.append(0.0)
            continue
        size = position_size(f["direction"], f.get("omega", 1.0), cap=cap)
        size = apply_guardrails(
            size,
            jump_proxy=f.get("jump_proxy", 0.0),
            jump_threshold=jump_threshold,
            funding_std_pctl=float(f.get("funding_std_pctl", 0.0)),
            funding_std_trigger=funding_std_trigger,
        )
        pnl = size * realized - abs(size) * cost
        positions.append(size)
        rets.append(pnl)
        if daily_stop_loss is not None and pnl <= -abs(daily_stop_loss):
            stopped = True
    # Turnover as sum of abs position changes
    turnover = 0.0
    for i in range(1, len(positions)):
        turnover += abs(positions[i] - positions[i - 1])
    return {
        "pnl_series": rets,
        "positions": positions,
        "turnover": turnover,
        "total_pnl": sum(rets),
        "avg_pnl": sum(rets) / len(rets) if rets else 0.0,
    }
