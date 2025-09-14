import datetime as dt

from src.etl.vega_aggregation import (
    aggregate_daily_net_vega,
    rolling_zscore,
    per_usd_volume,
)


def test_net_vega_aggregation_and_zscore():
    # Synthetic per-maturity greeks across 7 days for BTC
    # Fields: date, asset_symbol, maturity, vega, sign, usd_volume
    base_date = dt.date(2025, 1, 1)
    records = []
    daily_usd_volume = [1000, 1200, 1100, 900, 1000, 1050, 1150]
    # Construct vega so that net_vega increases linearly
    for d in range(7):
        asof = base_date + dt.timedelta(days=d)
        # three maturities with mix of signs
        day_recs = [
            {"asof_date_utc": asof, "asset_symbol": "BTC", "maturity": "1w", "vega": 10 + d, "sign": 1},
            {"asof_date_utc": asof, "asset_symbol": "BTC", "maturity": "2w", "vega": 5 + d, "sign": -1},
            {"asof_date_utc": asof, "asset_symbol": "BTC", "maturity": "1m", "vega": 3 + d, "sign": 1},
        ]
        # attach daily volume to the first rec for convenience (used in per-usd metric)
        day_recs[0]["usd_volume"] = daily_usd_volume[d]
        records.extend(day_recs)

    agg = aggregate_daily_net_vega(records)
    # Expect 7 rows, one per date
    assert len(agg) == 7
    # First day net_vega = (10*1) + (5*-1) + (3*1) = 8
    assert agg[0]["net_vega_total"] == 8
    # Second day = (11) + (-6) + (4) = 9
    assert agg[1]["net_vega_total"] == 9

    # Rolling zscore over window=5; first four days should be None
    z = rolling_zscore([row["net_vega_total"] for row in agg], window=5)
    assert z[:4] == [None, None, None, None]
    # On day 5 (index 4), zscore computed over [8,9,10,11,12] where last is 12
    assert z[4] is not None

    # Per-USD-volume metric
    per_usd = per_usd_volume(agg)
    assert abs(per_usd[0] - (8 / 1000)) < 1e-9

