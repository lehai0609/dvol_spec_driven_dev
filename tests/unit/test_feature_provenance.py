from __future__ import annotations

import datetime as dt

from src.features.builder import build_features_from_sources, freeze_inputs_at_cutoff


def test_feature_provenance_and_cutoff():
    dates = [dt.date(2025, 1, d) for d in range(1, 6)]
    dvol = [100.0, 101.0, 103.0, 102.0, 104.0]
    net = [1.0, 2.0, 3.0, 2.5, 2.0]
    z5 = [None, None, None, None, 0.1]
    per_usd = [0.001, 0.002, 0.0025, 0.0022, 0.0019]
    funding = [0.0001, 0.0002, 0.0000, -0.0001, 0.00005]
    usd_vol = [1e6, 1.2e6, 1.1e6, 0.9e6, 1.05e6]

    rows = build_features_from_sources(
        asset_symbol="BTC",
        asof_dates=dates,
        dvol_close=dvol,
        net_vega_daily=net,
        net_vega_z5=z5,
        net_vega_per_usd=per_usd,
        funding_rate=funding,
        usd_volume_24h=usd_vol,
        version="v1",
    )

    # Provenance present and has last_updated_utc
    for r in rows:
        assert "provenance" in r and "last_updated_utc" in r["provenance"]
        assert "feeds_used" in r["provenance"]
        assert "imputation_flags" in r

    # Cutoff enforcement removes future rows
    cutoff = dt.date(2025, 1, 3)
    frozen = freeze_inputs_at_cutoff(rows, cutoff)
    assert len(frozen) == 3
    assert max(r["asof_date_utc"] for r in frozen) <= cutoff

