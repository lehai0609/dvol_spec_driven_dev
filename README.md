# dvol_spec_driven_dev

Spec-driven implementation of a crypto implied volatility (DVOL) forecasting and trading pipeline.

Key paths
- Specs and plan: `specs/001-specify-feature-crypto/`
- Source code: `src/`
- Notebook-paired script: `notebooks/vol-iv-signal.py` (paired with `notebooks/vol-iv-signal.ipynb` via Jupytext)
- Tests: `tests/`

Quickstart (synthetic demo)
```bash
pip install -r requirements.txt
python notebooks/vol-iv-signal.py --run-date 2025-01-02 --model-id baseline_v1 --cost-scenario Base --output-dir data/artifacts
```

Build features from local CSVs, then run forecasts
```bash
# example CSVs (column-oriented with headers). Minimum columns:
# DVOL: asof_utc,asset_symbol,dvol_index
# Options greeks (optional): asof_utc,asset_symbol,vega,sign,usd_volume
# Funding (optional): asof_utc,asset_symbol,funding_rate_8h,funding_index
# OHLCV (optional): asof_utc,asset_symbol,open,high,low,close,volume

python -m src.pipeline.build_features \
  --asset BTC \
  --dvol-csv data/raw/dvol.csv \
  --options-csv data/raw/options_greeks.csv \
  --funding-csv data/raw/funding.csv \
  --ohlcv-csv data/raw/ohlcv.csv \
  --output data/features/btc_features.csv

python notebooks/vol-iv-signal.py --run-date 2025-01-02 \
  --model-id baseline_v1 --cost-scenario Base \
  --output-dir data/artifacts \
  --features-csv data/features/btc_features.csv
```

Outputs
- `data/artifacts/<DATE>/signal/BTC.json` and `report.html`
- `data/artifacts/<DATE>/metrics.json` (includes forecast metrics, backtest summary with sharpe/sortino/max drawdown and cost-scenario sensitivity)

NDD note
- The notebook is maintained via Jupytext. Edit `notebooks/vol-iv-signal.py` and sync to the `.ipynb`:
  ```bash
  jupytext --sync notebooks/vol-iv-signal.py
  ```

Notes
- This repository follows the spec-driven layout. See `specs/001-specify-feature-crypto/quickstart.md` for more.
