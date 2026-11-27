"""A3 Accept test: verify strict no-leakage, split boundaries, and history rules."""

from datetime import date, timedelta
from types import SimpleNamespace

from backend.ml.features import build_item_history_series, compute_causal_features_for_date
from backend.ml.train import get_split_dates


def _make_entry(d: date, cons: float, wasted: float = 1.0, closing: float = 2.0):
    return SimpleNamespace(
        entry_date=d,
        opening=cons + closing + wasted,
        delivered=0.0,
        closing=closing,
        wasted=wasted,
        consumption=cons,
    )


def test_split_dates_are_disjoint_and_ordered():
    splits = get_split_dates(date(2026, 5, 1))
    assert splits["train_end"] < splits["val_start"]
    assert splits["val_end"] < splits["test_start"]
    assert (splits["train_end"] - splits["train_start"]).days + 1 == 140
    assert (splits["val_end"] - splits["val_start"]).days + 1 == 20
    assert (splits["test_end"] - splits["test_start"]).days + 1 == 40


def test_causal_features_identical_when_target_and_future_rows_corrupted():
    start = date(2026, 5, 1)
    target = start + timedelta(days=20)
    base_entries = [_make_entry(start + timedelta(days=i), 30.0 + (i % 5), 1.2, 2.5) for i in range(20)]

    # Append target_date and future entries with extreme adversarial values
    corrupted_entries = list(base_entries) + [
        _make_entry(target, 99999.0, 8888.0, 7777.0),
        _make_entry(target + timedelta(days=1), 55555.0, 4444.0, 3333.0),
        _make_entry(target + timedelta(days=5), 11111.0, 2222.0, 1111.0),
    ]

    weather = {"temp_max": 32.0, "precipitation": 0.0, "heavy_rain": False}
    hol = {"is_holiday": False, "type": "none", "is_bakrid": False, "days_to_next_holiday": 5}

    h_clean = build_item_history_series(base_entries, target)
    h_corrupt = build_item_history_series(corrupted_entries, target)

    f_clean = compute_causal_features_for_date(h_clean, target, 1, weather, hol)
    f_corrupt = compute_causal_features_for_date(h_corrupt, target, 1, weather, hol)

    assert f_clean is not None and f_corrupt is not None
    assert f_clean["consumption_features"] == f_corrupt["consumption_features"]
    assert f_clean["waste_base_features"] == f_corrupt["waste_base_features"]
    assert f_clean["mean_14d"] == f_corrupt["mean_14d"]
    assert f_clean["latest_closing"] == f_corrupt["latest_closing"]
