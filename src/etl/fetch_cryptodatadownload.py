from __future__ import annotations

import datetime as dt
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from urllib.parse import urlencode
from urllib.request import urlopen, Request


BASE = "https://api.cryptodatadownload.com"


@dataclass
class FetchResult:
    ok: bool
    count: int
    path: Optional[str]
    error: Optional[str] = None


def _http_get_json(path: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    qs = f"?{urlencode(params)}" if params else ""
    url = f"{BASE}{path}{qs}"
    req = Request(url, headers={"User-Agent": "dvol-sdd/1.0"})
    with urlopen(req, timeout=30) as resp:  # nosec - public API
        data = resp.read()
        return json.loads(data.decode("utf-8"))


# --- Simple fetchers that return canonicalized rows (in-memory) ---

def get_dvol_rows(symbol: str, enddate: Optional[str], limit: int = 2500) -> List[Dict[str, Any]]:
    params = {"symbol": symbol, "enddate": enddate or "", "limit": limit, "return": "JSON"}
    payload = _http_get_json("/v1/data/ohlc/deribit/volatility", params)
    items = payload.get("result", [])
    return canonicalize_dvol(items)


def get_futures_rows(symbol: str, enddate: Optional[str], limit: int = 2500) -> List[Dict[str, Any]]:
    params = {"symbol": symbol, "enddate": enddate or "", "limit": limit, "return": "JSON"}
    payload = _http_get_json("/v1/data/ohlc/deribit/futures/", params)
    items = payload.get("result", [])
    return canonicalize_futures(items)


def get_options_greeks_maturities_rows(underlying: str, enddate: Optional[str], limit: int = 2500) -> List[Dict[str, Any]]:
    params = {"underlying": underlying, "enddate": enddate or "", "limit": limit, "return": "JSON"}
    payload = _http_get_json("/v1/data/summary/deribit/options/greeks/maturities/", params)
    items = payload.get("result", [])
    return canonicalize_options_greeks_maturities(items)


def get_funding_8h_rows(symbol: str, enddate: Optional[str], limit: int = 2500) -> List[Dict[str, Any]]:
    params = {"symbol": symbol, "enddate": enddate or "", "limit": limit, "return": "JSON"}
    payload = _http_get_json("/v1/data/ohlc/deribit/funding", params)
    items = payload.get("result", [])
    return canonicalize_funding_8h(items)


def get_onchain_rows(symbol: str, enddate: Optional[str], limit: int = 2500) -> List[Dict[str, Any]]:
    params = {"symbol": symbol, "enddate": enddate or "", "limit": limit, "return": "JSON"}
    payload = _http_get_json("/v1/data/summary/blockchain/blocks/", params)
    items = payload.get("result", [])
    return canonicalize_onchain(items)


def _ensure_dir(p: Path) -> None:
    p.mkdir(parents=True, exist_ok=True)


def _write_json(obj: Any, path: Path) -> None:
    _ensure_dir(path.parent)
    path.write_text(json.dumps(obj, indent=2))


def _iso_from_unix_or_date(unix: Optional[str], date_str: Optional[str]) -> str:
    if unix:
        # API returns milliseconds in strings
        ts_ms = int(unix)
        dt_obj = dt.datetime.utcfromtimestamp(ts_ms / 1000.0)
        return dt_obj.replace(microsecond=0).isoformat() + "Z"
    if date_str:
        try:
            # Handles YYYY-MM-DD or 'YYYY-MM-DD HH:MM:SS'
            if " " in date_str:
                d = dt.datetime.strptime(date_str, "%Y-%m-%d %H:%M:%S")
            else:
                d = dt.datetime.strptime(date_str, "%Y-%m-%d")
            return d.isoformat() + "Z"
        except Exception:
            pass
    raise ValueError("Could not derive ISO time from inputs")


def _ymd_parts(date_str: str) -> tuple[str, str, str]:
    year, month, day = date_str.split("-")
    return year, month, day


def fetch_dvol(symbol: str, enddate: Optional[str], limit: int = 2500, *, outdir: Optional[str] = None) -> FetchResult:
    params = {"symbol": symbol, "enddate": enddate or "", "limit": limit, "return": "JSON"}
    payload = _http_get_json("/v1/data/ohlc/deribit/volatility", params)
    items = payload.get("result", [])
    # Save raw
    saved: Optional[str] = None
    if outdir:
        run_date = enddate or dt.date.today().isoformat()
        y, m, d = _ymd_parts(run_date)
        p = Path(outdir) / "cryptodatadownload" / "volatility" / y / m / d / f"{symbol}.json"
        _write_json(payload, p)
        saved = str(p)
    return FetchResult(ok=True, count=len(items), path=saved)


def fetch_futures_ohlcv(symbol: str, enddate: Optional[str], limit: int = 2500, *, outdir: Optional[str] = None) -> FetchResult:
    params = {"symbol": symbol, "enddate": enddate or "", "limit": limit, "return": "JSON"}
    payload = _http_get_json("/v1/data/ohlc/deribit/futures/", params)
    items = payload.get("result", [])
    saved: Optional[str] = None
    if outdir:
        run_date = enddate or dt.date.today().isoformat()
        y, m, d = _ymd_parts(run_date)
        p = Path(outdir) / "cryptodatadownload" / "futures_ohlcv" / y / m / d / f"{symbol}.json"
        _write_json(payload, p)
        saved = str(p)
    return FetchResult(ok=True, count=len(items), path=saved)


def fetch_onchain(symbol: str, enddate: Optional[str], limit: int = 2500, *, outdir: Optional[str] = None) -> FetchResult:
    params = {"symbol": symbol, "enddate": enddate or "", "limit": limit, "return": "JSON"}
    payload = _http_get_json("/v1/data/summary/blockchain/blocks/", params)
    items = payload.get("result", [])
    saved: Optional[str] = None
    if outdir:
        run_date = enddate or dt.date.today().isoformat()
        y, m, d = _ymd_parts(run_date)
        p = Path(outdir) / "cryptodatadownload" / "onchain_blocks" / y / m / d / f"{symbol}.json"
        _write_json(payload, p)
        saved = str(p)
    return FetchResult(ok=True, count=len(items), path=saved)


def fetch_options_greeks_maturities(underlying: str, enddate: Optional[str], limit: int = 2500, *, outdir: Optional[str] = None) -> FetchResult:
    # Endpoint per spec; parameters may vary on CDC side
    params = {"underlying": underlying, "enddate": enddate or "", "limit": limit, "return": "JSON"}
    payload = _http_get_json("/v1/data/summary/deribit/options/greeks/maturities/", params)
    items = payload.get("result", [])
    saved: Optional[str] = None
    if outdir:
        run_date = enddate or dt.date.today().isoformat()
        y, m, d = _ymd_parts(run_date)
        p = Path(outdir) / "cryptodatadownload" / "options_greeks_maturities" / y / m / d / f"{underlying}.json"
        _write_json(payload, p)
        saved = str(p)
    return FetchResult(ok=True, count=len(items), path=saved)


def fetch_options_ohlcv(symbol: str, enddate: Optional[str], limit: int = 2500, *, outdir: Optional[str] = None) -> FetchResult:
    params = {"symbol": symbol, "enddate": enddate or "", "limit": limit, "return": "JSON"}
    payload = _http_get_json("/v1/data/ohlc/deribit/options/", params)
    items = payload.get("result", [])
    saved: Optional[str] = None
    if outdir:
        run_date = enddate or dt.date.today().isoformat()
        y, m, d = _ymd_parts(run_date)
        p = Path(outdir) / "cryptodatadownload" / "options_ohlcv" / y / m / d / f"{symbol}.json"
        _write_json(payload, p)
        saved = str(p)
    return FetchResult(ok=True, count=len(items), path=saved)


def fetch_funding_8h(symbol: str, enddate: Optional[str], limit: int = 2500, *, outdir: Optional[str] = None) -> FetchResult:
    """
    Fetch Deribit funding/interest 8h summaries.
    Endpoint per vendor docs: /v1/data/ohlc/deribit/funding
    """
    params = {"symbol": symbol, "enddate": enddate or "", "limit": limit, "return": "JSON"}
    payload = _http_get_json("/v1/data/ohlc/deribit/funding", params)
    items = payload.get("result", [])
    saved: Optional[str] = None
    if outdir:
        run_date = enddate or dt.date.today().isoformat()
        y, m, d = _ymd_parts(run_date)
        p = Path(outdir) / "cryptodatadownload" / "funding_8h" / y / m / d / f"{symbol}.json"
        _write_json(payload, p)
        saved = str(p)
    # Consider 0 items as not-ok for health purposes
    return FetchResult(ok=(len(items) > 0), count=len(items), path=saved)


def write_health(run_date: dt.date, outdir: str, status: Dict[str, Any]) -> str:
    # outdir is expected to be the health root (e.g., data/artifacts/health)
    # Do not append an extra "health" component here.
    hp = Path(outdir) / run_date.isoformat() / "cryptodatadownload.json"
    _write_json(status, hp)
    return str(hp)


# --- Canonicalization helpers (Parquet) ---

def canonicalize_dvol(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for it in items:
        iso = _iso_from_unix_or_date(it.get("unix"), it.get("date"))
        rows.append(
            {
                "asof_utc": iso,
                "asset_symbol": it.get("symbol"),
                "dvol_index": float(it.get("close")),
                "source": "cryptodatadownload",
            }
        )
    return rows


def canonicalize_futures(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for it in items:
        iso = _iso_from_unix_or_date(it.get("unix"), it.get("date"))
        sym = it.get("symbol", "")
        asset = sym.split("-")[0] if "-" in sym else sym
        vol_usd = it.get("base_volume") or it.get("volume_usd") or it.get("volume")
        rows.append(
            {
                "asof_utc": iso,
                "asset_symbol": asset,
                "open": float(it.get("open")),
                "high": float(it.get("high")),
                "low": float(it.get("low")),
                "close": float(it.get("close")),
                "volume": float(vol_usd) if vol_usd is not None else None,
                "units": "USD" if it.get("base_volume") or it.get("volume_usd") else "base",
                "source": "cryptodatadownload",
            }
        )
    return rows


def canonicalize_onchain(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    # Map a subset of fields for simplicity
    for it in items:
        iso = _iso_from_unix_or_date(None, it.get("Date"))
        sym = it.get("Symbol", "").upper()
        # Prefer total transactions as a primary metric
        tx = it.get("Total Transactions")
        if tx is not None:
            rows.append(
                {
                    "asof_utc": iso,
                    "asset_symbol": "BTC" if sym.startswith("BTC") else ("ETH" if sym.startswith("ETH") else sym),
                    "metric_name": "total_transactions",
                    "metric_value": float(tx),
                    "source": "cryptodatadownload",
                }
            )
    return rows


def canonicalize_options_greeks_maturities(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for it in items:
        # Field names may vary; handle common cases
        # date may be "date" or "Date"; underlying may be "underlying" or "Symbol"
        date_val = it.get("date") or it.get("Date")
        iso = _iso_from_unix_or_date(it.get("unix"), date_val) if (it.get("unix") or date_val) else None
        if not iso:
            continue
        underlying = it.get("underlying") or it.get("Symbol") or it.get("asset")
        maturity = it.get("maturity") or it.get("expiry") or it.get("expiration")
        rows.append(
            {
                "asof_utc": iso,
                "asset_symbol": str(underlying).upper() if underlying else None,
                "maturity": maturity,
                "net_vega": float(it.get("net_vega")) if it.get("net_vega") is not None else None,
                "usd_volume": float(it.get("usd_volume")) if it.get("usd_volume") is not None else None,
                "net_delta": float(it.get("net_delta")) if it.get("net_delta") is not None else None,
                "avg_iv": float(it.get("avg_iv")) if it.get("avg_iv") is not None else None,
                "source": "cryptodatadownload",
            }
        )
    return rows


def canonicalize_funding_8h(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for it in items:
        date_val = it.get("date") or it.get("Date")
        iso = _iso_from_unix_or_date(it.get("unix"), date_val) if (it.get("unix") or date_val) else None
        if not iso:
            continue
        sym = it.get("symbol") or it.get("Symbol")
        rows.append(
            {
                "asof_utc": iso,
                "asset_symbol": sym,
                "funding_rate_8h": float(it.get("interest_8h")) if it.get("interest_8h") is not None else (float(it.get("funding_rate_8h")) if it.get("funding_rate_8h") is not None else 0.0),
                "funding_index": float(it.get("index_price")) if it.get("index_price") is not None else None,
                "source": "cryptodatadownload",
            }
        )
    return rows


def write_parquet(rows: List[Dict[str, Any]], path: Path) -> Optional[str]:
    try:
        import pyarrow as pa  # type: ignore
        import pyarrow.parquet as pq  # type: ignore
    except Exception:
        return None
    _ensure_dir(path.parent)
    # Normalize rows into columns
    if not rows:
        # still create an empty file to signal partition existence
        tbl = pa.table({})
    else:
        cols: Dict[str, Any] = {}
        keys = set()
        for r in rows:
            keys.update(r.keys())
        keys = sorted(list(keys))
        for k in keys:
            cols[k] = [r.get(k) for r in rows]
        tbl = pa.table(cols)
    pq.write_table(tbl, str(path))
    return str(path)
