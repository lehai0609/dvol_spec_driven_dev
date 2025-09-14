import datetime as dt

from src.features.validators import assert_no_leakage


def test_feature_table_no_leakage():
    # Build a tiny feature table with dates and a label that looks forward
    # features must only depend on data up to T, labels are T+H - T
    data = [
        {"asof_date_utc": dt.date(2025, 1, 1), "feat_x": 1.0, "dvol_close": 100.0},
        {"asof_date_utc": dt.date(2025, 1, 2), "feat_x": 2.0, "dvol_close": 102.0},
        {"asof_date_utc": dt.date(2025, 1, 3), "feat_x": 3.0, "dvol_close": 101.0},
    ]

    # Labels: future change over horizons
    # 1d label for 2025-01-01 uses dvol_close[2025-01-02] - dvol_close[2025-01-01] = 2
    # The validator checks that features for a date do not include any column with
    # suffix "_tplus" or flagged as using future indices.
    # Here we deliberately include a future-leaking feature to confirm detection.
    leaking = [
        {**data[0], "feat_leak_tplus1": 999.0},
        {**data[1]},
        {**data[2]},
    ]

    try:
        assert_no_leakage(leaking)
    except AssertionError as e:
        # Expected to raise due to the _tplus pattern
        assert "leakage" in str(e).lower()
    else:
        raise AssertionError("Leakage was not detected")

    # Non-leaking variant should pass
    assert_no_leakage(data)

