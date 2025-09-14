import datetime as dt
import json
import os
from pathlib import Path


def test_headless_run_produces_artifacts(tmp_path: Path):
    run_date = dt.date(2025, 1, 2)
    out_dir = tmp_path / "data" / "artifacts" / run_date.isoformat()
    out_dir.mkdir(parents=True, exist_ok=True)

    # Prefer calling the paired script directly (fast, no external deps)
    from notebooks.vol_iv_signal import run_pipeline

    run_pipeline(
        run_date=run_date,
        run_mode="batch",
        model_id="baseline_v1",
        cost_scenario="Base",
        output_dir=str(out_dir),
        seed=42,
    )

    signal_path = out_dir / "signal" / "BTC.json"
    report_path = out_dir / "report.html"
    assert signal_path.exists(), "signal.json not created"
    assert report_path.exists(), "report.html not created"

    payload = json.loads(signal_path.read_text())
    assert payload["units"] == "index_points"
    assert payload["horizon"] in {"1d", "7d", "14d"}
