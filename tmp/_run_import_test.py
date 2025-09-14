import datetime as dt
import os
import tempfile

from notebooks.vol_iv_signal import run_pipeline


def main():
    d = tempfile.mkdtemp()
    out = os.path.join(d, "data", "artifacts", "2025-01-02")
    os.makedirs(out, exist_ok=True)
    run_pipeline(
        run_date=dt.date(2025, 1, 2),
        run_mode="batch",
        model_id="baseline_v1",
        cost_scenario="Base",
        output_dir=out,
        seed=42,
    )
    files = sorted(os.listdir(out))
    print("OK", files)


if __name__ == "__main__":
    main()

