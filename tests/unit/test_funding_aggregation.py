import datetime as dt

from src.etl.funding import aggregate_funding_8h_to_daily, funding_zscore_5d


def test_funding_8h_to_daily_and_zscore():
    # Two days of funding intervals for BTC-PERPETUAL
    # Day 1: three 8h intervals sum to 0.00015
    # Day 2: three 8h intervals sum to -0.00003
    base = dt.datetime(2025, 1, 1)
    recs = [
        {
            "asof_utc": (base + dt.timedelta(hours=0)).isoformat() + "Z",
            "asset_symbol": "BTC-PERPETUAL",
            "funding_rate_8h": 0.00005,
            "funding_index": 43000.0,
        },
        {
            "asof_utc": (base + dt.timedelta(hours=8)).isoformat() + "Z",
            "asset_symbol": "BTC-PERPETUAL",
            "funding_rate_8h": 0.00007,
            "funding_index": 43100.0,
        },
        {
            "asof_utc": (base + dt.timedelta(hours=16)).isoformat() + "Z",
            "asset_symbol": "BTC-PERPETUAL",
            "funding_rate_8h": 0.00003,
            "funding_index": 43200.0,
        },
        # Day 2
        {
            "asof_utc": (base + dt.timedelta(days=1, hours=0)).isoformat() + "Z",
            "asset_symbol": "BTC-PERPETUAL",
            "funding_rate_8h": -0.00001,
            "funding_index": 42900.0,
        },
        {
            "asof_utc": (base + dt.timedelta(days=1, hours=8)).isoformat() + "Z",
            "asset_symbol": "BTC-PERPETUAL",
            "funding_rate_8h": -0.00002,
            "funding_index": 42850.0,
        },
        {
            "asof_utc": (base + dt.timedelta(days=1, hours=16)).isoformat() + "Z",
            "asset_symbol": "BTC-PERPETUAL",
            "funding_rate_8h": 0.0,
            "funding_index": 42800.0,
        },
    ]

    daily = aggregate_funding_8h_to_daily(recs)
    assert len(daily) == 2

    assert daily[0]["asof_date_utc"] == dt.date(2025, 1, 1)
    assert abs(daily[0]["funding_rate"] - 0.00015) < 1e-12
    # last index seen becomes the close proxy
    assert abs(daily[0]["funding_index_close"] - 43200.0) < 1e-9

    assert daily[1]["asof_date_utc"] == dt.date(2025, 1, 2)
    assert abs(daily[1]["funding_rate"] - (-0.00003)) < 1e-12
    assert abs(daily[1]["funding_index_close"] - 42800.0) < 1e-9

    # z-score requires at least 5 days; leading positions are None
    # Extend with 3 more neutral days
    for i in range(3):
        daily.append(
            {
                "asof_date_utc": dt.date(2025, 1, 3 + i),
                "asset_symbol": "BTC-PERPETUAL",
                "funding_rate": 0.0,
                "funding_index_close": None,
            }
        )

    z = funding_zscore_5d(daily)
    assert z[:4] == [None, None, None, None]
    assert z[4] is not None

