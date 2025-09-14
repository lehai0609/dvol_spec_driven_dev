from __future__ import annotations

import datetime as dt
from collections import defaultdict
from typing import Dict, Iterable, List, Optional, Sequence, Tuple


def aggregate_daily_net_vega(records: Iterable[Dict]) -> List[Dict]:
    """
    Aggregate per-maturity greeks to daily net vega totals per asset/date.

    Input records expected keys:
      - asof_date_utc: date
      - asset_symbol: str
      - maturity: str (ignored for aggregation)
      - vega: float
      - sign: int in {-1, 1}
      - usd_volume: float (optional; used for per-usd metric)

    Returns: list of dicts sorted by (asof_date_utc, asset_symbol) with keys
      - asof_date_utc, asset_symbol, net_vega_total, usd_volume
    """
    grouped: Dict[Tuple[dt.date, str], Dict[str, float]] = defaultdict(lambda: {"net": 0.0, "usd": None})

    for rec in records:
        asof: dt.date = rec["asof_date_utc"]
        asset: str = rec["asset_symbol"]
        vega = float(rec["vega"]) * (1 if int(rec.get("sign", 1)) >= 0 else -1)
        k = (asof, asset)
        grouped[k]["net"] += vega
        if rec.get("usd_volume") is not None:
            grouped[k]["usd"] = float(rec["usd_volume"])

    rows: List[Dict] = []
    for (asof, asset), vals in sorted(grouped.items()):
        rows.append(
            {
                "asof_date_utc": asof,
                "asset_symbol": asset,
                "net_vega_total": float(vals["net"]),
                "usd_volume": vals["usd"],
            }
        )
    return rows


def rolling_zscore(values: Sequence[float], window: int = 5) -> List[Optional[float]]:
    """
    Compute rolling z-score over the given window size.
    Returns None until there are `window` observations.
    If std == 0, returns 0 for that position.
    """
    if window <= 1:
        raise ValueError("window must be > 1")
    out: List[Optional[float]] = []
    for i in range(len(values)):
        if i < window - 1:
            out.append(None)
            continue
        window_slice = values[i - window + 1 : i + 1]
        mean = sum(window_slice) / window
        var = sum((v - mean) ** 2 for v in window_slice) / window
        std = var ** 0.5
        if std == 0:
            out.append(0.0)
        else:
            out.append((values[i] - mean) / std)
    return out


def per_usd_volume(daily_rows: Sequence[Dict], eps: float = 1e-9) -> List[Optional[float]]:
    """
    Compute net_vega_per_usd_volume for each aggregated daily row.
    Returns list of floats (or None if usd_volume missing).
    """
    out: List[Optional[float]] = []
    for row in daily_rows:
        usd = row.get("usd_volume")
        if usd is None:
            out.append(None)
        else:
            out.append(float(row["net_vega_total"]) / (float(usd) + eps))
    return out

