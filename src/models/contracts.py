from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Any, Dict, Optional


@dataclass
class RawDvol:
    asof_utc: dt.datetime
    asset_symbol: str
    dvol_index: float
    source: str
    provenance: Dict[str, Any]


@dataclass
class RawOptionsGreeks:
    asof_utc: dt.datetime
    asset_symbol: str
    contract_id: Optional[str]
    expiry: dt.date
    strike: float
    delta: float
    vega: float
    gamma: float
    theta: float
    implied_vol: float
    mid_price: Optional[float]
    bid: Optional[float]
    ask: Optional[float]
    source: str
    provenance: Dict[str, Any]


@dataclass
class RawFunding:
    asof_utc: dt.datetime
    asset_symbol: str
    funding_rate_8h: float
    funding_index: Optional[float]
    source: str
    provenance: Dict[str, Any]


@dataclass
class RawOhlcv:
    asof_utc: dt.datetime  # period end (UTC)
    asset_symbol: str
    open: float
    high: float
    low: float
    close: float
    volume: float
    source: str
    provenance: Dict[str, Any]


@dataclass
class RawOnchain:
    asof_utc: dt.datetime
    asset_symbol: str
    metric_name: str
    metric_value: float
    provenance: Dict[str, Any]


@dataclass
class FeatureDaily:
    asset_symbol: str
    asof_date_utc: dt.date
    dvol_close: float
    target_1d_abs_dvol: Optional[float]
    target_7d_abs_dvol: Optional[float]
    target_14d_abs_dvol: Optional[float]
    net_vega: Optional[float]
    net_vega_zscore_5d: Optional[float]
    net_vega_per_usd_volume: Optional[float]
    funding_rate: Optional[float]
    usd_volume_24h: Optional[float]
    version: str
    imputation_flags: Dict[str, bool]
    provenance: Dict[str, Any]

