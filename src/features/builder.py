from __future__ import annotations

import datetime as dt
from typing import Dict, Iterable, List, Optional


def compute_targets(dates: List[dt.date], dvol_close: List[float]) -> Dict[str, List[Optional[float]]]:
    out_1d: List[Optional[float]] = []
    out_7d: List[Optional[float]] = []
    out_14d: List[Optional[float]] = []
    n = len(dates)
    for i in range(n):
        # 1d: DVOL[t+1] - DVOL[t]
        out_1d.append((dvol_close[i + 1] - dvol_close[i]) if i + 1 < n else None)
        out_7d.append((dvol_close[i + 7] - dvol_close[i]) if i + 7 < n else None)
        out_14d.append((dvol_close[i + 14] - dvol_close[i]) if i + 14 < n else None)
    return {"target_1d": out_1d, "target_7d": out_7d, "target_14d": out_14d}


def build_feature_table(
    asset_symbol: str,
    asof_dates: List[dt.date],
    dvol_close: List[float],
    net_vega_total: Optional[List[Optional[float]]] = None,
    net_vega_zscore_5d: Optional[List[Optional[float]]] = None,
    net_vega_per_usd_volume: Optional[List[Optional[float]]] = None,
    version: str = "v1",
) -> List[Dict]:
    targets = compute_targets(asof_dates, dvol_close)
    rows: List[Dict] = []
    for i, d in enumerate(asof_dates):
        row: Dict = {
            "asset_symbol": asset_symbol,
            "asof_date_utc": d,
            "dvol_close": dvol_close[i],
            "target_1d_abs_dvol": targets["target_1d"][i],
            "target_7d_abs_dvol": targets["target_7d"][i],
            "target_14d_abs_dvol": targets["target_14d"][i],
            "version": version,
            "imputation_flags": {},
            "provenance": {"feeds_used": ["synthetic"], "last_updated_utc": dt.datetime.utcnow().isoformat() + "Z"},
        }
        if net_vega_total is not None:
            row["net_vega"] = net_vega_total[i]
        if net_vega_zscore_5d is not None:
            row["net_vega_zscore_5d"] = net_vega_zscore_5d[i]
        if net_vega_per_usd_volume is not None:
            row["net_vega_per_usd_volume"] = net_vega_per_usd_volume[i]
        rows.append(row)
    return rows


def _iso_now_utc() -> str:
    return dt.datetime.utcnow().replace(microsecond=0).isoformat() + "Z"


def build_features_from_sources(
    asset_symbol: str,
    asof_dates: List[dt.date],
    dvol_close: List[float],
    net_vega_daily: Optional[List[Optional[float]]] = None,
    net_vega_z5: Optional[List[Optional[float]]] = None,
    net_vega_per_usd: Optional[List[Optional[float]]] = None,
    funding_rate: Optional[List[Optional[float]]] = None,
    usd_volume_24h: Optional[List[Optional[float]]] = None,
    version: str = "v1",
) -> List[Dict]:
    rows = build_feature_table(
        asset_symbol,
        asof_dates,
        dvol_close,
        net_vega_total=net_vega_daily,
        net_vega_zscore_5d=net_vega_z5,
        net_vega_per_usd_volume=net_vega_per_usd,
        version=version,
    )
    for i, r in enumerate(rows):
        if funding_rate is not None:
            r["funding_rate"] = funding_rate[i]
        if usd_volume_24h is not None:
            r["usd_volume_24h"] = usd_volume_24h[i]
        # Ensure provenance present and updated
        r.setdefault("provenance", {})
        r["provenance"].setdefault("feeds_used", ["synthetic"])
        r["provenance"]["last_updated_utc"] = _iso_now_utc()
        # Always initialize imputation flags if missing
        r.setdefault("imputation_flags", {})
        # Populate imputation flags for missing optional fields
        flags = r["imputation_flags"]
        if r.get("net_vega") is None:
            flags["net_vega_missing"] = True
        if r.get("funding_rate") is None:
            flags["funding_missing"] = True
        if r.get("usd_volume_24h") is None:
            flags["usd_volume_missing"] = True
    return rows


def freeze_inputs_at_cutoff(rows: List[Dict], cutoff_date: dt.date) -> List[Dict]:
    """
    Enforce FR-002: remove any feature rows beyond the cutoff T (inclusive allowed).
    """
    return [r for r in rows if r.get("asof_date_utc") <= cutoff_date]
