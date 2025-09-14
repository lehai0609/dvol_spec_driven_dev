from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from typing import Any, Dict, Optional


REQUIRED_KEYS = {
    "horizon": str,
    "forecast_dvol": (int, float),
    "direction": str,
    "confidence": (int, float),
    "tau": (int, float),
    "units": str,
    "asof_utc": str,
    "version": str,
    "asset_symbol": str,
    "model_id": str,
    "provenance": dict,
}


@dataclass
class Signal:
    horizon: str
    forecast_dvol: float
    direction: str
    confidence: float
    tau: float
    units: str
    asof_utc: str
    version: str
    asset_symbol: str
    model_id: str
    provenance: Dict[str, Any]
    # Optional extensions per spec/plan
    omega: Optional[float] = None  # 0..1 normalized size/strength
    ensemble_std: Optional[float] = None
    recommended_action: Optional[str] = None  # long|short|none
    recommended_size: Optional[float] = None  # 0..1

    def to_json(self) -> str:
        data = {k: v for k, v in asdict(self).items() if v is not None}
        return json.dumps(data, separators=(",", ":"))


def validate_signal_json(payload: Dict[str, Any]) -> None:
    for k, typ in REQUIRED_KEYS.items():
        if k not in payload:
            raise AssertionError(f"Missing key: {k}")
        if not isinstance(payload[k], typ):
            raise AssertionError(f"Invalid type for {k}: expected {typ}, got {type(payload[k])}")

    if payload["units"] != "index_points":
        raise AssertionError("units must be 'index_points'")
    if payload["horizon"] not in {"1d", "7d", "14d"}:
        raise AssertionError("horizon must be one of {'1d','7d','14d'}")
    if payload["direction"] not in {"up", "down", "flat"}:
        raise AssertionError("direction must be 'up', 'down', or 'flat'")
    conf = float(payload["confidence"])  # cast ok
    if not (0.0 <= conf <= 1.0):
        raise AssertionError("confidence must be in [0,1]")
    # Optional fields validation if present
    if "recommended_action" in payload:
        if payload["recommended_action"] not in {"long", "short", "none"}:
            raise AssertionError("recommended_action must be 'long', 'short', or 'none'")
    if "recommended_size" in payload:
        rs = float(payload["recommended_size"])
        if not (0.0 <= rs <= 1.0):
            raise AssertionError("recommended_size must be within [0,1]")
    if "omega" in payload:
        om = float(payload["omega"])  # cast ok
        if not (0.0 <= om <= 1.0):
            raise AssertionError("omega must be within [0,1]")
