from __future__ import annotations

import datetime as dt
from typing import Dict, Iterable, List, Optional, Tuple, Union

from .baselines import baseline_forecast_abs_dvol, direction_label, ensemble_uncertainty


def _ensemble_baseline(feature_rows: List[Dict], horizon: str) -> Tuple[float, float]:
    # Create a tiny ensemble by varying the mean-reversion multiplier
    if len(feature_rows) < 2:
        return 0.0, 0.0
    dvol_t = feature_rows[-1]["dvol_close"]
    dvol_tm1 = feature_rows[-2]["dvol_close"]
    delta = dvol_t - dvol_tm1
    coefs = [-0.4, -0.5, -0.6]
    if horizon == "7d":
        scale = 7 ** 0.5
    elif horizon == "14d":
        scale = 14 ** 0.5
    else:
        scale = 1.0
    preds = [c * delta * scale for c in coefs]
    mean = sum(preds) / len(preds)
    unc = ensemble_uncertainty(preds)
    return mean, unc


def walk_forward_forecast(
    feature_rows_by_date: List[List[Dict]],
    horizons: Iterable[str] = ("1d", "7d", "14d"),
    tau_points: Union[float, Dict[str, float]] = 1.5,
) -> Dict[str, List[Dict]]:
    """
    Given a sequence of snapshots of feature rows up to each date, produce forecasts per horizon.
    Returns dict mapping horizon -> list of forecast dicts with keys:
      forecast_dvol, direction, confidence, tau, horizon
    """
    out: Dict[str, List[Dict]] = {h: [] for h in horizons}
    # Support per-horizon thresholds; fall back to single scalar
    def _tau_for(h: str) -> float:
        if isinstance(tau_points, dict):
            return float(tau_points.get(h, 1.5))
        return float(tau_points)
    for snapshot in feature_rows_by_date:
        for h in horizons:
            mean_pred, unc = _ensemble_baseline(snapshot, h)
            tau_h = _tau_for(h)
            direction = direction_label(mean_pred, tau_h)
            conf = min(1.0, abs(mean_pred) / (tau_h * 2.0))
            out[h].append(
                {
                    "forecast_dvol": float(mean_pred),
                    "uncertainty": float(unc),
                    "direction": direction,
                    "confidence": float(conf),
                    "tau": float(tau_h),
                    "horizon": h,
                }
            )
    return out
