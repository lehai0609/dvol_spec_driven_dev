from __future__ import annotations

import argparse
import csv
import datetime as dt
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

from src.etl.ingest_dvol import parse_dvol_rows
from src.etl.ingest_options import parse_options_greeks_rows
from src.etl.ingest_ohlcv import parse_ohlcv_rows
from src.etl.ingest_onchain import parse_onchain_rows
from src.etl.funding import aggregate_funding_8h_to_daily, parse_funding_rows
from src.etl.vega_aggregation import (
    aggregate_daily_net_vega,
    per_usd_volume,
    rolling_zscore,
)
from src.features.builder import build_features_from_sources


def _read_csv(path: Optional[str]) -> List[Dict]:
    if not path:
        return []
    p = Path(path)
    if not p.exists():
        return []
    rows: List[Dict] = []
    with p.open("r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rows.append(row)
    return rows


def _date_key(ts: dt.datetime) -> dt.date:
    return ts.date()


def _group_daily_close_dvol(rows: List[Dict], asset: str) -> Dict[dt.date, float]:
    parsed = parse_dvol_rows(rows)
    # sort by timestamp per date, keep last close per date
    daily: Dict[Tuple[dt.date, str], List[Tuple[dt.datetime, float]]] = {}
    for r in parsed:
        if r["asset_symbol"] != asset:
            continue
        k = (_date_key(r["asof_utc"]), r["asset_symbol"])
        daily.setdefault(k, []).append((r["asof_utc"], float(r["dvol_index"])) )
    out: Dict[dt.date, float] = {}
    for (d, _), vals in daily.items():
        vals.sort(key=lambda t: t[0])
        out[d] = vals[-1][1]
    return out


def _aggregate_net_vega_daily(rows: List[Dict], asset: str) -> Dict[dt.date, Dict[str, Optional[float]]]:
    # Map options rows to expected schema for aggregation
    parsed = parse_options_greeks_rows(rows)
    prepped: List[Dict] = []
    usd_seen: Dict[dt.date, float] = {}
    for r in parsed:
        if r["asset_symbol"] != asset:
            continue
        asof_date = _date_key(r["asof_utc"])
        sign = r.get("delta")
        # If explicit 'sign' provided in CSV, prefer it; else derive from delta sign if present; default +1
        s = 1
        if "sign" in r:
            try:
                s = 1 if int(r["sign"]) >= 0 else -1
            except Exception:
                s = 1
        elif sign is not None:
            s = 1 if float(sign) >= 0 else -1
        prepped.append(
            {
                "asof_date_utc": asof_date,
                "asset_symbol": asset,
                "maturity": str(r.get("expiry", "na")),
                "vega": float(r.get("vega", 0.0)),
                "sign": s,
                "usd_volume": r.get("usd_volume"),
            }
        )
        if r.get("usd_volume") is not None:
            usd_seen[asof_date] = float(r["usd_volume"])  # last seen

    agg = aggregate_daily_net_vega(prepped)
    # Backfill usd_volume from last seen per date if aggregator row missed it
    for row in agg:
        if row.get("usd_volume") is None and row["asof_date_utc"] in usd_seen:
            row["usd_volume"] = usd_seen[row["asof_date_utc"]]

    # Build dict keyed by date
    out: Dict[dt.date, Dict[str, Optional[float]]] = {}
    for row in agg:
        out[row["asof_date_utc"]] = {
            "net_vega": row["net_vega_total"],
            "usd_volume": row.get("usd_volume"),
        }
    return out


def _aggregate_funding_daily(rows: List[Dict], asset: str) -> Dict[dt.date, float]:
    parsed = parse_funding_rows(rows)
    daily = aggregate_funding_8h_to_daily(parsed)
    out: Dict[dt.date, float] = {}
    for r in daily:
        if r["asset_symbol"] == asset:
            out[r["asof_date_utc"]] = float(r["funding_rate"])
    return out


def _aggregate_ohlcv_volume_daily(rows: List[Dict], asset: str) -> Dict[dt.date, float]:
    parsed = parse_ohlcv_rows(rows)
    out: Dict[dt.date, float] = {}
    for r in parsed:
        if r["asset_symbol"] != asset:
            continue
        d = _date_key(r["asof_utc"])
        out[d] = out.get(d, 0.0) + float(r["volume"])
    return out


def _aggregate_onchain_daily(rows: List[Dict], asset: str) -> Dict[dt.date, float]:
    parsed = parse_onchain_rows(rows)
    out: Dict[dt.date, float] = {}
    for r in parsed:
        if r["asset_symbol"].lower() != asset.lower():
            continue
        d = _date_key(r["asof_utc"])
        out[d] = out.get(d, 0.0) + float(r.get("metric_value", 0.0))
    return out

def build_features_from_csv(
    asset_symbol: str,
    dvol_csv: Optional[str],
    options_csv: Optional[str],
    funding_csv: Optional[str],
    ohlcv_csv: Optional[str],
    onchain_csv: Optional[str],
    output_path: str,
) -> Path:
    dvol_rows = _read_csv(dvol_csv)
    opt_rows = _read_csv(options_csv)
    fund_rows = _read_csv(funding_csv)
    ohlc_rows = _read_csv(ohlcv_csv)
    onch_rows = _read_csv(onchain_csv)

    dvol_daily = _group_daily_close_dvol(dvol_rows, asset_symbol)
    dates = sorted(dvol_daily.keys())
    net_vega_daily_dict = _aggregate_net_vega_daily(opt_rows, asset_symbol) if opt_rows else {}
    funding_daily = _aggregate_funding_daily(fund_rows, asset_symbol) if fund_rows else {}
    usd_vol_daily = _aggregate_ohlcv_volume_daily(ohlc_rows, asset_symbol) if ohlc_rows else {}
    onchain_daily = _aggregate_onchain_daily(onch_rows, asset_symbol) if onch_rows else {}

    # Align vectors to master DVOL dates
    dvol_close = [dvol_daily.get(d) for d in dates]
    net_vals = [net_vega_daily_dict.get(d, {}).get("net_vega") for d in dates]
    usd_vals = [usd_vol_daily.get(d) for d in dates]
    # zscore expects numbers; use 0.0 for missing when computing, then keep None where net is None
    z_input = [float(x) if x is not None else 0.0 for x in net_vals]
    zscores = rolling_zscore(z_input, window=5)
    per_usd = []
    for net, usd in zip(net_vals, usd_vals):
        if net is None or usd is None:
            per_usd.append(None)
        else:
            per_usd.append(float(net) / (float(usd) + 1e-9))
    funding_vals = [funding_daily.get(d) for d in dates]
    onchain_vals = [onchain_daily.get(d) for d in dates]

    rows = build_features_from_sources(
        asset_symbol=asset_symbol,
        asof_dates=dates,
        dvol_close=dvol_close,
        net_vega_daily=net_vals,
        net_vega_z5=zscores,
        net_vega_per_usd=per_usd,
        funding_rate=funding_vals,
        usd_volume_24h=usd_vals,
        # include generic on-chain aggregate (optional)
        # expose as provenance-friendly column name
        version="v1",
    )

    out_p = Path(output_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    # Write CSV with JSON-ish for provenance and imputation_flags
    fieldnames = [
        "asset_symbol",
        "asof_date_utc",
        "dvol_close",
        "target_1d_abs_dvol",
        "target_7d_abs_dvol",
        "target_14d_abs_dvol",
        "net_vega",
        "net_vega_zscore_5d",
        "net_vega_per_usd_volume",
        "funding_rate",
        "usd_volume_24h",
        "version",
        "imputation_flags",
        "provenance",
    ]
    with out_p.open("w", newline="", encoding="utf-8") as f:
        # Extend schema with on-chain aggregate if present
        if any(v is not None for v in onchain_vals):
            if "onchain_metric_total" not in fieldnames:
                fieldnames.append("onchain_metric_total")
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in rows:
            writer.writerow(
                {
                    "asset_symbol": r["asset_symbol"],
                    "asof_date_utc": r["asof_date_utc"].isoformat(),
                    "dvol_close": r.get("dvol_close"),
                    "target_1d_abs_dvol": r.get("target_1d_abs_dvol"),
                    "target_7d_abs_dvol": r.get("target_7d_abs_dvol"),
                    "target_14d_abs_dvol": r.get("target_14d_abs_dvol"),
                    "net_vega": r.get("net_vega"),
                    "net_vega_zscore_5d": r.get("net_vega_zscore_5d"),
                    "net_vega_per_usd_volume": r.get("net_vega_per_usd_volume"),
                    "funding_rate": r.get("funding_rate"),
                    "usd_volume_24h": r.get("usd_volume_24h"),
                    "version": r.get("version", "v1"),
                    "imputation_flags": str(r.get("imputation_flags", {})),
                    "provenance": str(r.get("provenance", {})),
                    "onchain_metric_total": onchain_daily.get(r["asof_date_utc"]) if onch_rows else None,
                }
            )
    return out_p


def main():
    parser = argparse.ArgumentParser(description="Build DVOL feature table from CSV inputs")
    parser.add_argument("--asset", required=True, help="Asset symbol, e.g., BTC")
    parser.add_argument("--dvol-csv", required=True, help="Path to DVOL CSV")
    parser.add_argument("--options-csv", help="Path to options greeks CSV (optional)")
    parser.add_argument("--funding-csv", help="Path to funding CSV (optional)")
    parser.add_argument("--ohlcv-csv", help="Path to OHLCV CSV (optional)")
    parser.add_argument("--onchain-csv", help="Path to on-chain summary CSV (optional)")
    parser.add_argument("--output", required=True, help="Output features CSV path")
    args = parser.parse_args()

    out = build_features_from_csv(
        asset_symbol=args.asset,
        dvol_csv=args.dvol_csv,
        options_csv=args.options_csv,
        funding_csv=args.funding_csv,
        ohlcv_csv=args.ohlcv_csv,
        onchain_csv=args.onchain_csv,
        output_path=args.output,
    )
    print(str(out))


if __name__ == "__main__":
    main()
