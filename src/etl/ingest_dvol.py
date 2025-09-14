from __future__ import annotations

import datetime as dt
from typing import Dict, Iterable, List, Optional


def parse_dvol_rows(rows: Iterable[Dict], source: str = "synthetic") -> List[Dict]:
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
                "dvol_index": float(r["dvol_index"]),
                "source": source,
                "provenance": r.get("provenance", {"source": source}),
            }
        )
    return out

