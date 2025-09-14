import datetime as dt

import json

from src.interface.signal_schema import validate_signal_json, Signal


def test_signal_schema_validator():
    payload = {
        "horizon": "1d",
        "forecast_dvol": 3.2,
        "direction": "up",
        "confidence": 0.78,
        "tau": 1.5,
        "units": "index_points",
        "asof_utc": dt.datetime(2025, 1, 2, 0, 0, 0).isoformat() + "Z",
        "version": "v1",
        "asset_symbol": "BTC",
        "model_id": "baseline_v1",
        "provenance": {"features_version": "v1", "cutoff_utc": "2025-01-01T00:00:00Z"},
    }

    # Should validate without raising
    validate_signal_json(payload)

    # Round-trip via dataclass-like structure
    s = Signal(**payload)
    as_json = json.loads(s.to_json())
    validate_signal_json(as_json)

