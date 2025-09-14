# ---
# jupyter:
#   jupytext:
#     formats: ipynb,py:percent
#     text_representation:
#       extension: .py
#       format_name: percent
#       format_version: '1.3'
#       jupytext_version: 1.17.3
#   kernelspec:
#     display_name: Python 3
#     language: python
#     name: python3
# ---

# %%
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

# %% [markdown]
# # DVOL Forecasting & Trading (Notebook Interface)
#
# Notebook-Driven Development interface for the DVOL project.
#
# This notebook presents the pipeline step-by-step and writes artifacts to
# `data/artifacts/<DATE>/`.

# %% tags=["parameters"]
# Parameters (papermill overrides these on headless runs)
import datetime as dt

run_date: str = "2025-01-02"
run_mode: str = "batch"
model_id: str = "baseline_v1"
cost_scenario: str = "Base"  # Best|Base|Conservative
output_dir: str = "data/artifacts"  # or data/artifacts/<DATE>
seed: int = 42
features_csv: str | None = None  # e.g., data/features/btc_features.csv
asset_symbol: str = "BTC"

run_date = dt.date.fromisoformat(run_date)

# %% [markdown]
# ## Setup & Imports
# - Ensures repository root on `sys.path`
# - Imports modeling, interfaces, and backtest utilities

# %%
import csv
import json
import os
import sys
from pathlib import Path
from typing import Dict, List

IS_NOTEBOOK = (
    "ipykernel" in sys.modules
    or any(k in os.environ for k in ("PAPERMILL_INPUT_PATH", "PAPERMILL_OUTPUT_PATH", "PAPERMILL_PARAMS"))
)


def _find_repo_root(start: Path) -> Path:
    p = start
    for _ in range(6):
        if (p / "src").exists():
            return p
        if p.parent == p:
            break
        p = p.parent
    return start


# Ensure repository root is importable in both script and notebook contexts
try:
    here = Path(__file__).resolve()
    repo_root = here.parents[1]
except NameError:
    # __file__ is not defined in notebooks; infer from CWD
    repo_root = _find_repo_root(Path.cwd())

if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

from src.models.harness import walk_forward_forecast
from src.interface.signal_schema import Signal, validate_signal_json
from src.backtest.metrics import forecast_metrics, backtest_summary
from src.backtest.dvol_futures import simulate_trades


# %% [markdown]
# ## Resolve Output Directory
# If `output_dir` is a base directory, append the run date; otherwise use as-is.

# %%
out_dir = Path(output_dir)
if out_dir.name != run_date.isoformat():
    out_dir = out_dir / run_date.isoformat()
out_dir.mkdir(parents=True, exist_ok=True)
print(f"Artifacts will be written under: {out_dir}")


# %% [markdown]
# ## Step 1: Load/Build Features up to Cut-off (T-1)
# - Uses provided `features_csv` if set; otherwise, uses a tiny synthetic demo series.

# %%
snapshots: List[List[Dict]] = []
dvol_series: Dict[dt.date, float] = {}
cutoff_date = run_date - dt.timedelta(days=1)

if features_csv:
    rows: List[Dict] = []
    with open(features_csv, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for r in reader:
            if r.get("asset_symbol") != asset_symbol:
                continue
            d = (
                dt.date.fromisoformat(r["asof_date_utc"]) if isinstance(r["asof_date_utc"], str) else r["asof_date_utc"]
            )
            if d <= cutoff_date:
                rows.append({
                    "asset_symbol": asset_symbol,
                    "asof_date_utc": d,
                    "dvol_close": float(r["dvol_close"]),
                })
    rows.sort(key=lambda x: x["asof_date_utc"])  # oldest->newest
    ordered_dates = [r["asof_date_utc"] for r in rows]
    dvol_series = {r["asof_date_utc"]: r["dvol_close"] for r in rows}
    for i in range(len(rows)):
        snapshots.append(rows[: i + 1])
    d0 = ordered_dates[-1]
else:
    # Synthetic DVOL closes up to freeze date (T-1)
    d2 = run_date - dt.timedelta(days=3)
    d1 = run_date - dt.timedelta(days=2)
    d0 = run_date - dt.timedelta(days=1)
    dvol_series = {d2: 100.0, d1: 103.0, d0: 101.0}
    ordered_dates = [d2, d1, d0]
    for i in range(len(ordered_dates)):
        part: List[Dict] = []
        for j in range(i + 1):
            part.append({
                "asset_symbol": asset_symbol,
                "asof_date_utc": ordered_dates[j],
                "dvol_close": dvol_series[ordered_dates[j]],
            })
        snapshots.append(part)

print(f"Loaded {len(ordered_dates)} DVOL closes through cut-off {d0}.")


# %% [markdown]
# ## Step 2: Forecasts Across Horizons
# - 1d/7d/14d forecasts with per-horizon thresholds

# %%
tau_map = {"1d": 0.5, "7d": 1.5, "14d": 2.5}
forecasts = walk_forward_forecast(snapshots, horizons=("1d", "7d", "14d"), tau_points=tau_map)
primary = forecasts["1d"][-1]
print("Primary (1d) forecast:", primary)


# %% [markdown]
# ## Step 3: Build Signal and Write JSON

# %%
tau = float(primary["tau"])
dir_to_action = {"up": "long", "down": "short", "flat": "none"}
action = dir_to_action.get(primary["direction"], "none")
omega = min(1.0, max(0.0, abs(float(primary["forecast_dvol"])) / (tau if tau > 0 else 1.0)))
size = 0.0 if action == "none" else omega

signal = Signal(
    horizon="1d",
    forecast_dvol=float(primary["forecast_dvol"]),
    direction=primary["direction"],
    confidence=float(primary["confidence"]),
    tau=tau,
    units="index_points",
    asof_utc=dt.datetime.combine(run_date, dt.time()).isoformat() + "Z",
    version="v1",
    asset_symbol=asset_symbol,
    model_id=model_id,
    provenance={
        "features_version": "v1",
        "cutoff_utc": dt.datetime.combine(ordered_dates[-1], dt.time()).isoformat() + "Z",
    },
    omega=omega,
    ensemble_std=float(primary.get("uncertainty", 0.0)),
    recommended_action=action,
    recommended_size=size,
)

payload: Dict = json.loads(signal.to_json())
validate_signal_json(payload)
sig_dir = out_dir / "signal"
sig_dir.mkdir(parents=True, exist_ok=True)
sig_path = sig_dir / f"{asset_symbol}.json"
sig_path.write_text(json.dumps(payload, indent=2))
print(f"Wrote signal: {sig_path}")


# %% [markdown]
# ## Step 4: Metrics and Backtest
# - Compute simple realized vs predicted metrics (1d history)
# - Simulate trades and cost-scenario sensitivity

# %%
realized_series: List[float] = []
pred_series: List[float] = []
for i in range(len(ordered_dates) - 1):
    realized_series.append(dvol_series[ordered_dates[i + 1]] - dvol_series[ordered_dates[i]])
    pred_series.append(forecasts["1d"][i]["forecast_dvol"])

f_metrics = forecast_metrics(realized_series, pred_series)
fc_for_bt = [
    {"direction": forecasts["1d"][i]["direction"], "omega": 1.0, "jump_proxy": 0.0}
    for i in range(len(pred_series))
]
bt = simulate_trades(fc_for_bt, realized_series, cost_scenario=cost_scenario)
bt_best = simulate_trades(fc_for_bt, realized_series, cost_scenario="Best")
bt_base = bt
bt_cons = simulate_trades(fc_for_bt, realized_series, cost_scenario="Conservative")
bt_summary = backtest_summary(bt["pnl_series"])  # sharpe/sortino/maxDD

print("Forecast metrics:", f_metrics)
print("Backtest summary:", bt_summary)
print("Cost sensitivity totals:", {
    "Best": bt_best["total_pnl"],
    "Base": bt_base["total_pnl"],
    "Conservative": bt_cons["total_pnl"],
})


# %% [markdown]
# ## Step 5: Write Report and Metrics Artifacts

# %%
html = [
    f"<html><head><title>DVOL Report {run_date}</title></head><body>",
    "<h1>DVOL Signal Report</h1>",
    f"<p>Date: {run_date}</p>",
    f"<p>Asset: {asset_symbol}</p>",
    f"<p>Model: {model_id}</p>",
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

html.append("<h2>Metrics</h2>")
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

metrics = {
    "run_date": run_date.isoformat(),
    "asset_symbol": asset_symbol,
    "primary": payload,
    "forecasts": {h: forecasts[h][-1] for h in ("1d", "7d", "14d")},
    "cost_scenario": cost_scenario,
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
print(f"Wrote artifacts: {out_dir / 'report.html'} and {out_dir / 'metrics.json'}")


# %% [markdown]
# ## CLI support (script mode)
# When executed as a script (notebook kernel absent), delegate to the importable
# runner to support `python notebooks/vol-iv-signal.py --args...`.

# %%
if __name__ == "__main__" and not IS_NOTEBOOK:
    # Delegate to the importable module with underscores
    from notebooks.vol_iv_signal import main as _cli_main

    _cli_main()
