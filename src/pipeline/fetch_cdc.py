from __future__ import annotations

import argparse
import datetime as dt
from pathlib import Path
from typing import Dict

from src.etl.fetch_cryptodatadownload import (
    fetch_dvol,
    fetch_futures_ohlcv,
    fetch_onchain,
    fetch_options_greeks_maturities,
    fetch_options_ohlcv,
    fetch_funding_8h,
    write_health,
    canonicalize_dvol,
    canonicalize_futures,
    canonicalize_onchain,
    canonicalize_options_greeks_maturities,
    canonicalize_funding_8h,
    write_parquet,
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch CryptoDataDownload feeds and write raw + health")
    parser.add_argument("--run-date", required=False, help="Run date YYYY-MM-DD (defaults to today UTC)")
    parser.add_argument("--asset", action="append", default=["BTC"], help="Asset symbol(s), e.g., BTC, ETH")
    parser.add_argument("--raw-root", default="data/raw", help="Root directory for raw outputs")
    parser.add_argument("--parquet-root", default="data/raw/parquet", help="Root directory for canonical Parquet")
    parser.add_argument("--health-root", default="data/artifacts/health", help="Root for health JSON")
    args = parser.parse_args()

    run_date = dt.date.fromisoformat(args.run_date) if args.run_date else dt.datetime.utcnow().date()
    enddate = run_date.isoformat()
    raw_root = args.raw_root

    status: Dict[str, Dict] = {
        "run_date": run_date.isoformat(),
        "feeds": {},
        "ok": True,
        "degraded": False,
        "critical_missing": [],
    }
    for asset in args.asset:
        asset_status: Dict[str, Dict] = {}
        # DVOL
        try:
            r1 = fetch_dvol(asset, enddate=enddate, limit=2500, outdir=raw_root)
            ok1 = (r1.count > 0)
            asset_status["dvol"] = {"ok": ok1, "count": r1.count, "path": r1.path}
            # write canonical parquet if available
            if ok1:
                # read raw back and canonicalize quickly
                import json
                items = json.loads(Path(r1.path).read_text())["result"] if r1.path else []
                rows = canonicalize_dvol(items)
                p = Path(args.parquet_root) / "cryptodatadownload" / "volatility" / f"asof_date={enddate}" / f"{asset}.parquet"
                written = write_parquet(rows, p)
                if written:
                    asset_status["dvol"]["parquet"] = written
            else:
                status["ok"] = False
                status["degraded"] = True
                status["critical_missing"].append({"asset": asset, "feed": "dvol"})
        except Exception as e:
            asset_status["dvol"] = {"ok": False, "error": str(e)}
            status["ok"] = False
            status["degraded"] = True
            status["critical_missing"].append({"asset": asset, "feed": "dvol", "error": str(e)})

        # Futures OHLCV (use PERPETUAL for base)
        fut_symbol = f"{asset}-PERPETUAL"
        try:
            r2 = fetch_futures_ohlcv(fut_symbol, enddate=enddate, limit=2500, outdir=raw_root)
            ok2 = (r2.count > 0)
            asset_status["futures_ohlcv"] = {"ok": ok2, "count": r2.count, "path": r2.path}
            if ok2:
                import json
                items = json.loads(Path(r2.path).read_text())["result"] if r2.path else []
                rows = canonicalize_futures(items)
                p = Path(args.parquet_root) / "cryptodatadownload" / "futures_ohlcv" / f"asof_date={enddate}" / f"{asset}.parquet"
                written = write_parquet(rows, p)
                if written:
                    asset_status["futures_ohlcv"]["parquet"] = written
        except Exception as e:
            asset_status["futures_ohlcv"] = {"ok": False, "error": str(e)}
            status["ok"] = False

        # Options greeks maturities
        try:
            r4 = fetch_options_greeks_maturities(asset, enddate=enddate, limit=2500, outdir=raw_root)
            ok4 = (r4.count > 0)
            asset_status["options_greeks_maturities"] = {"ok": ok4, "count": r4.count, "path": r4.path}
            if ok4:
                import json
                items = json.loads(Path(r4.path).read_text())["result"] if r4.path else []
                rows = canonicalize_options_greeks_maturities(items)
                p = Path(args.parquet_root) / "cryptodatadownload" / "options_greeks_maturities" / f"asof_date={enddate}" / f"{asset}.parquet"
                written = write_parquet(rows, p)
                if written:
                    asset_status["options_greeks_maturities"]["parquet"] = written
            else:
                status["ok"] = False
                status["degraded"] = True
                status["critical_missing"].append({"asset": asset, "feed": "options_greeks_maturities"})
        except Exception as e:
            asset_status["options_greeks_maturities"] = {"ok": False, "error": str(e)}
            status["ok"] = False
            status["degraded"] = True
            status["critical_missing"].append({"asset": asset, "feed": "options_greeks_maturities", "error": str(e)})

        # Funding 8h for perpetual
        try:
            r5 = fetch_funding_8h(fut_symbol, enddate=enddate, limit=2500, outdir=raw_root)
            ok5 = (r5.count > 0)
            asset_status["funding_8h"] = {"ok": ok5, "count": r5.count, "path": r5.path}
            if ok5:
                import json
                items = json.loads(Path(r5.path).read_text())["result"] if r5.path else []
                rows = canonicalize_funding_8h(items)
                p = Path(args.parquet_root) / "cryptodatadownload" / "funding_8h" / f"asof_date={enddate}" / f"{asset}.parquet"
                written = write_parquet(rows, p)
                if written:
                    asset_status["funding_8h"]["parquet"] = written
        except Exception as e:
            asset_status["funding_8h"] = {"ok": False, "error": str(e)}
            status["ok"] = False

        # On-chain summaries (cdc uses lowercase btc/eth)
        try:
            r3 = fetch_onchain(asset.lower(), enddate=enddate, limit=2500, outdir=raw_root)
            ok3 = (r3.count > 0)
            asset_status["onchain_blocks"] = {"ok": ok3, "count": r3.count, "path": r3.path}
            if ok3:
                import json
                items = json.loads(Path(r3.path).read_text())["result"] if r3.path else []
                rows = canonicalize_onchain(items)
                p = Path(args.parquet_root) / "cryptodatadownload" / "onchain_blocks" / f"asof_date={enddate}" / f"{asset}.parquet"
                written = write_parquet(rows, p)
                if written:
                    asset_status["onchain_blocks"]["parquet"] = written
        except Exception as e:
            asset_status["onchain_blocks"] = {"ok": False, "error": str(e)}
            status["ok"] = False

        status["feeds"][asset] = asset_status

    write_health(run_date, args.health_root, status)
    print(f"OK={status['ok']} written health for {run_date}")


if __name__ == "__main__":
    main()
