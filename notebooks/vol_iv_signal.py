from __future__ import annotations

# ---
# jupyter:
#   jupytext:
#     formats: ipynb,py:percent
#     text_representation:
#       extension: .py
#       format_name: percent
#       format_version: '1.3'
#       jupytext_version: '1.16.0'
# ---

import datetime as dt
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

# Ensure repository root is on sys.path for `src` imports
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.interface.signal_schema import Signal, validate_signal_json
from src.models.harness import walk_forward_forecast
from src.backtest.metrics import forecast_metrics, backtest_summary
from src.backtest.dvol_futures import simulate_trades


@dataclass
class Params:
    run_date: dt.date
    run_mode: str
    model_id: str
    cost_scenario: str
    output_dir: str
    seed: int = 42
    tau: float = 1.5  # legacy single threshold
    asset_symbol: str = "BTC"
    features_csv: Optional[str] = None


def _simple_forecast(prev_close: float, last_close: float) -> float:
    # Baseline: forecast absolute change as mean-reversion fraction
    # positive if last move was up, negative if down, magnitude damped
    delta = last_close - prev_close
    return -0.5 * delta


def run_pipeline(
    run_date: dt.date,
    run_mode: str,
    model_id: str,
    cost_scenario: str,
    output_dir: str,
    seed: int = 42,
    features_csv: Optional[str] = None,
):
    params = Params(
        run_date=run_date,
        run_mode=run_mode,
        model_id=model_id,
        cost_scenario=cost_scenario,
        output_dir=output_dir,
        seed=seed,
    )

    out_dir = Path(params.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # Use features CSV if provided; otherwise synthetic demo
    snapshots: List[List[Dict]] = []
    dvol_series: Dict[dt.date, float] = {}
    cutoff_date = params.run_date - dt.timedelta(days=1)
    if features_csv:
        import csv

        rows: List[Dict] = []
        with open(features_csv, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for r in reader:
                if r.get("asset_symbol") != params.asset_symbol:
                    continue
                d = dt.date.fromisoformat(r["asof_date_utc"]) if isinstance(r["asof_date_utc"], str) else r["asof_date_utc"]
                if d <= cutoff_date:
                    rows.append({
                        "asset_symbol": params.asset_symbol,
                        "asof_date_utc": d,
                        "dvol_close": float(r["dvol_close"]),
                    })
        rows.sort(key=lambda x: x["asof_date_utc"]) 
        ordered_dates = [r["asof_date_utc"] for r in rows]
        dvol_series = {r["asof_date_utc"]: r["dvol_close"] for r in rows}
        for i in range(len(rows)):
            snapshots.append(rows[: i + 1])
        d0 = ordered_dates[-1]
    else:
        # Synthetic DVOL closes for multiple days up to freeze date (T-1)
        d2 = params.run_date - dt.timedelta(days=3)
        d1 = params.run_date - dt.timedelta(days=2)
        d0 = params.run_date - dt.timedelta(days=1)
        dvol_series = {d2: 100.0, d1: 103.0, d0: 101.0}
        ordered_dates = [d2, d1, d0]
        for i in range(len(ordered_dates)):
            part = []
            for j in range(i + 1):
                part.append({
                    "asset_symbol": params.asset_symbol,
                    "asof_date_utc": ordered_dates[j],
                    "dvol_close": dvol_series[ordered_dates[j]],
                })
            snapshots.append(part)

    # Per-horizon thresholds per plan defaults: 0.5/1.5/2.5 points
    tau_map = {"1d": 0.5, "7d": 1.5, "14d": 2.5}
    forecasts = walk_forward_forecast(
        snapshots, horizons=("1d", "7d", "14d"), tau_points=tau_map
    )

    # Choose primary horizon for signal payload
    primary = forecasts["1d"][-1]
    tau = float(primary["tau"])
    # Determine action/size from direction
    dir_to_action = {"up": "long", "down": "short", "flat": "none"}
    action = dir_to_action.get(primary["direction"], "none")
    # Map forecast strength to omega in [0,1]
    omega = min(1.0, max(0.0, abs(float(primary["forecast_dvol"])) / (tau if tau > 0 else 1.0)))
    size = 0.0 if action == "none" else omega

    signal = Signal(
        horizon="1d",
        forecast_dvol=float(primary["forecast_dvol"]),
        direction=primary["direction"],
        confidence=float(primary["confidence"]),
        tau=tau,
        units="index_points",
        asof_utc=dt.datetime.combine(params.run_date, dt.time()).isoformat() + "Z",
        version="v1",
        asset_symbol=params.asset_symbol,
        model_id=params.model_id,
        provenance={
            "features_version": "v1",
            "cutoff_utc": dt.datetime.combine(d0, dt.time()).isoformat() + "Z",
        },
        omega=omega,
        ensemble_std=float(primary.get("uncertainty", 0.0)),
        recommended_action=action,
        recommended_size=size,
    )

    payload: Dict = json.loads(signal.to_json())
    validate_signal_json(payload)
    # Write to per-spec path: {output_dir}/signal/{asset}.json
    sig_dir = out_dir / "signal"
    sig_dir.mkdir(parents=True, exist_ok=True)
    (sig_dir / f"{params.asset_symbol}.json").write_text(json.dumps(payload, indent=2))

    # Minimal HTML report summarizing multi-horizon forecasts
    html = [
        f"<html><head><title>DVOL Report {params.run_date}</title></head><body>",
        "<h1>DVOL Signal Report</h1>",
        f"<p>Date: {params.run_date}</p>",
        f"<p>Asset: {params.asset_symbol}</p>",
        f"<p>Model: {params.model_id}</p>",
        f"<p>Primary Horizon: {payload['horizon']}</p>",
        f"<p>Forecast dDVOL: {payload['forecast_dvol']} points</p>",
        f"<p>Direction: {payload['direction']} (tau={payload['tau']}, conf={payload['confidence']})</p>",
        "<h2>Other Horizons</h2>",
    ]
    for h in ("7d", "14d"):
        comp = forecasts[h][-1]
        html.append(
            f"<p>{h}: forecast={comp['forecast_dvol']:.3f}, conf={comp['confidence']:.2f}, unc={comp['uncertainty']:.3f}</p>"
        )
    # Add metric summaries into report
    html.append("<h2>Metrics</h2>")
    # f_metrics and bt computed below; placeholders appended after computation
    # We'll append these placeholders and replace them when writing the file
    # Compute simple 1d forecast vs realized metrics on available history
    realized_series = []
    pred_series = []
    # We have predictions for each snapshot; realized 1d changes for the first two windows
    # realized at d2->d1 and d1->d0
    hist_dates = ordered_dates
    for i in range(len(hist_dates) - 1):
        realized_series.append(dvol_series[hist_dates[i + 1]] - dvol_series[hist_dates[i]])
        pred_series.append(forecasts["1d"][i]["forecast_dvol"])

    f_metrics = forecast_metrics(realized_series, pred_series)
    # Backtest summary using direction/omega=1.0 on the same pairs
    fc_for_bt = [
        {"direction": forecasts["1d"][i]["direction"], "omega": 1.0, "jump_proxy": 0.0}
        for i in range(len(pred_series))
    ]
    bt = simulate_trades(fc_for_bt, realized_series, cost_scenario=params.cost_scenario)
    bt_summary = backtest_summary(bt["pnl_series"])  # includes sharpe, sortino, max_drawdown
    # Sensitivity across cost scenarios
    bt_best = simulate_trades(fc_for_bt, realized_series, cost_scenario="Best")
    bt_base = bt
    bt_cons = simulate_trades(fc_for_bt, realized_series, cost_scenario="Conservative")

    html.append(
        f"<p>Forecast metrics (1d history): RMSE={f_metrics['rmse']:.4f}, MAE={f_metrics['mae']:.4f}, Spearman={f_metrics['spearman']:.3f}, HitRate={f_metrics['hit_rate']:.2f}</p>"
    )
    html.append(
        f"<p>Backtest summary: avg={bt_summary['avg_return']:.4f}, total={bt_summary['total_return']:.4f}, sharpe={bt_summary['sharpe']:.2f}, sortino={bt_summary['sortino']:.2f}, maxDD={bt_summary['max_drawdown']:.4f}, n={len(bt['pnl_series'])}, turnover={bt.get('turnover', 0.0):.2f}</p>"
    )
    html.append("<h2>Cost Sensitivity</h2>")
    html.append(
        f"<p>Best: total={bt_best['total_pnl']:.4f} | Base: total={bt_base['total_pnl']:.4f} | Conservative: total={bt_cons['total_pnl']:.4f}</p>"
    )
    html.append("</body></html>")
    (out_dir / "report.html").write_text("\n".join(html))

    # Minimal metrics for traceability with multi-horizon outputs
    metrics = {
        "run_date": params.run_date.isoformat(),
        "asset_symbol": params.asset_symbol,
        "primary": payload,
        "forecasts": {h: forecasts[h][-1] for h in ("1d", "7d", "14d")},
        "cost_scenario": params.cost_scenario,
        "forecast_metrics": f_metrics,
        "backtest_summary": {
            **bt_summary,
            "n_trades": len(bt["pnl_series"]),
            "turnover": bt.get("turnover", 0.0),
        },
        "cost_sensitivity": {
            "Best": {"total_return": bt_best["total_pnl"], "avg_return": bt_best["avg_pnl"]},
            "Base": {"total_return": bt_base["total_pnl"], "avg_return": bt_base["avg_pnl"]},
            "Conservative": {"total_return": bt_cons["total_pnl"], "avg_return": bt_cons["avg_pnl"]},
        },
    }
    (out_dir / "metrics.json").write_text(json.dumps(metrics, indent=2))

    return payload


def main():
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--run-date", required=True, help="YYYY-MM-DD")
    parser.add_argument("--model-id", default="baseline_v1")
    parser.add_argument("--cost-scenario", default="Base")
    parser.add_argument("--output-dir", default="data/artifacts")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--features-csv", help="Optional features CSV for forecasts")
    args = parser.parse_args()

    run_date = dt.datetime.strptime(args.run_date, "%Y-%m-%d").date()
    output_dir = os.path.join(args.output_dir, run_date.isoformat())
    run_pipeline(
        run_date=run_date,
        run_mode="batch",
        model_id=args.model_id,
        cost_scenario=args.cost_scenario,
        output_dir=output_dir,
        seed=args.seed,
        features_csv=args.features_csv,
    )


if __name__ == "__main__":
    main()
