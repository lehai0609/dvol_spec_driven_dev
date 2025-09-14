# Quickstart: DVOL Forecasting & Trading (Synthetic)

Prereqs
- Python 3.11
- `pip install -r requirements.txt` (for full stack; for synthetic demo only stdlib is used)

Run a headless synthetic pipeline
```bash
python notebooks/vol-iv-signal.py --run-date 2025-01-02 --model-id baseline_v1 --cost-scenario Base --output-dir data/artifacts
```

Fetch raw data from CryptoDataDownload (optional)
```bash
python -m src.pipeline.fetch_cdc --run-date 2025-01-02 --asset BTC --asset ETH --raw-root data/raw --health-root data/artifacts/health
```

Or build features from local CSVs and use them in the run
```bash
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

Artifacts
- `data/artifacts/2025-01-02/signal/BTC.json` - DVOL signal payload
- `data/artifacts/2025-01-02/report.html` - minimal HTML report
- `data/artifacts/2025-01-02/metrics.json` - quick metrics summary

Notes
- Notebook Driven Development (NDD): `notebooks/vol-iv-signal.ipynb` is paired with `notebooks/vol-iv-signal.py` via Jupytext. Edit the `.py` percent file and sync to notebook:
  ```bash
  jupytext --sync notebooks/vol-iv-signal.py
  ```
- This demo uses synthetic data and a simple mean-reversion baseline to satisfy the spec's acceptance contract without vendor access.
- The library modules are under `src/` and `notebooks/vol_iv_signal.py` contains an importable `run_pipeline` used by tests and the CLI.
