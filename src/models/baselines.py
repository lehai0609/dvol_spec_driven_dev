from __future__ import annotations

from typing import Dict, List, Optional


def baseline_forecast_abs_dvol(feature_rows: List[Dict], horizon: str = "1d") -> Optional[float]:
    """
    Simple baseline: mean reversion of last observed absolute delta.
    For horizon 1d, forecast = -0.5 * (DVOL[t] - DVOL[t-1]).
    For longer horizons, scale by sqrt(h) heuristic.
    """
    if len(feature_rows) < 2:
        return None
    dvol_t = feature_rows[-1]["dvol_close"]
    dvol_tm1 = feature_rows[-2]["dvol_close"]
    delta = dvol_t - dvol_tm1
    if horizon == "1d":
        return -0.5 * delta
    elif horizon == "7d":
        return (-0.5 * delta) * (7 ** 0.5)
    elif horizon == "14d":
        return (-0.5 * delta) * (14 ** 0.5)
    else:
        return -0.5 * delta


def direction_label(forecast_abs_points: float, tau_points: float) -> str:
    if forecast_abs_points >= tau_points:
        return "up"
    if forecast_abs_points <= -tau_points:
        return "down"
    return "flat"


def ensemble_uncertainty(component_forecasts: List[float]) -> float:
    if not component_forecasts:
        return 0.0
    mean = sum(component_forecasts) / len(component_forecasts)
    var = sum((x - mean) ** 2 for x in component_forecasts) / len(component_forecasts)
    return var ** 0.5

