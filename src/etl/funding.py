from __future__ import annotations

import datetime as dt
from collections import defaultdict
from typing import Dict, Iterable, List, Optional, Tuple

from .vega_aggregation import rolling_zscore


def parse_funding_rows(rows: Iterable[Dict], source: str = "synthetic") -> List[Dict]:
    out: List[Dict] = []
    for r in rows:
        asof = r["asof_utc"]
        if isinstance(asof, str):
            asof_dt = dt.datetime.fromisoformat(asof.rstrip("Z"))
        else:
            asof_dt = asof
        out.append(
            {
                "asof_utc": asof_dt,
                "asset_symbol": r["asset_symbol"],
                "funding_rate_8h": float(r.get("funding_rate_8h", 0.0)),
                "funding_index": (
                    float(r["funding_index"]) if r.get("funding_index") is not None else None
                ),
                "source": source,
                "provenance": r.get("provenance", {"source": source}),
            }
        )
    return out


def aggregate_funding_8h_to_daily(records: Iterable[Dict]) -> List[Dict]:
    """
    Aggregate Deribit funding/interest 8h intervals to daily funding rate per asset.

    Expected keys per record:
      - asof_utc: datetime (UTC) or ISO string
      - asset_symbol: str (e.g., BTC-PERPETUAL)
      - funding_rate_8h: float (e.g., Deribit `interest_8h`)
      - funding_index: float (optional; e.g., `index_price`)

    Returns rows sorted by (asof_date_utc, asset_symbol) with keys:
      - asof_date_utc: date
      - asset_symbol: str
      - funding_rate: float (sum of funding_rate_8h over the UTC day)
      - funding_index_close: Optional[float] (last seen index for the day)
    """
    daily: Dict[Tuple[dt.date, str], Dict[str, Optional[float]]] = defaultdict(
        lambda: {"sum": 0.0, "index": None}
    )

    for rec in records:
        asof_raw = rec.get("asof_utc")
        if isinstance(asof_raw, str):
            # attempt to parse ISO-8601; tolerate trailing Z
            s = asof_raw.rstrip("Z")
            asof_dt = dt.datetime.fromisoformat(s)
        elif isinstance(asof_raw, dt.datetime):
            asof_dt = asof_raw
        else:
            raise ValueError("asof_utc must be datetime or ISO string")

        date_key = asof_dt.date()
        asset = rec["asset_symbol"]
        rate8h = float(rec.get("funding_rate_8h", 0.0))
        k = (date_key, asset)
        daily[k]["sum"] = float(daily[k]["sum"] or 0.0) + rate8h

        if rec.get("funding_index") is not None:
            daily[k]["index"] = float(rec["funding_index"])  # last seen index becomes close proxy

    rows: List[Dict] = []
    for (date_key, asset), vals in sorted(daily.items()):
        rows.append(
            {
                "asof_date_utc": date_key,
                "asset_symbol": asset,
                "funding_rate": float(vals["sum"] or 0.0),
                "funding_index_close": vals["index"],
            }
        )
    return rows


def funding_zscore_5d(daily_rows: List[Dict]) -> List[Optional[float]]:
    values = [float(r["funding_rate"]) for r in daily_rows]
    return rolling_zscore(values, window=5)
