from __future__ import annotations

import datetime as dt
from typing import Dict, Iterable, List


def parse_ohlcv_rows(rows: Iterable[Dict], source: str = "synthetic") -> List[Dict]:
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
                "open": float(r["open"]),
                "high": float(r["high"]),
                "low": float(r["low"]),
                "close": float(r["close"]),
                "volume": float(r["volume"]),
                "source": source,
                "provenance": r.get("provenance", {"source": source, "units": "USD"}),
            }
        )
    return out

