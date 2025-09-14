from __future__ import annotations

import datetime as dt
from typing import Dict, Iterable, List, Optional


def parse_options_greeks_rows(rows: Iterable[Dict], source: str = "synthetic") -> List[Dict]:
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
                "contract_id": r.get("contract_id"),
                "expiry": r.get("expiry"),
                "strike": float(r["strike"]),
                "delta": float(r.get("delta", 0.0)),
                "vega": float(r.get("vega", 0.0)),
                "gamma": float(r.get("gamma", 0.0)),
                "theta": float(r.get("theta", 0.0)),
                "implied_vol": float(r.get("implied_vol", 0.0)),
                "mid_price": r.get("mid_price"),
                "bid": r.get("bid"),
                "ask": r.get("ask"),
                "source": source,
                "provenance": r.get("provenance", {"source": source}),
            }
        )
    return out

