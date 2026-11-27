"""Strictly causal feature engineering for pooled consumption & waste models."""

from datetime import date, timedelta
import numpy as np
import pandas as pd

from backend.external.holidays import get_holiday_context, get_holidays_for_year
from backend.external.weather import get_archive_weather, get_forecast_weather

CONSUMPTION_FEATURES = [
    "lag_1_norm",
    "lag_7_norm",
    "roll7_mean_norm",
    "roll7_std_norm",
    "dow",
    "is_weekend",
    "holiday_type_code",
    "is_bakrid",
    "days_to_next_holiday",
    "temp_max",
    "precipitation",
    "heavy_rain",
    "shelf_life_bucket",
]

WASTE_FEATURES = [
    "yesterday_waste_ratio",
    "roll7_waste_ratio",
    "leftover_ratio",
    "pred_cons_over_opening",
    "shelf_life_days",
    "shelf_life_bucket",
    "dow",
    "is_weekend",
    "holiday_type_code",
    "is_bakrid",
    "days_to_next_holiday",
    "temp_max",
    "precipitation",
    "heavy_rain",
]

HOLIDAY_TYPE_MAP = {
    "none": 0,
    "general": 1,
    "non_veg_dip": 2,
    "non_veg_peak": 3,
}


def shelf_life_bucket(shelf_life_days: int) -> int:
    if shelf_life_days <= 2:
        return 0
    if shelf_life_days <= 14:
        return 1
    return 2


def build_item_history_series(entries: list, before_date: date) -> pd.DataFrame:
    """Return sorted DataFrame of entries strictly before `before_date`."""
    rows = [
        {
            "entry_date": e.entry_date,
            "opening": float(e.opening),
            "delivered": float(e.delivered),
            "closing": float(e.closing),
            "wasted": float(e.wasted),
            "consumption": float(e.consumption),
        }
        for e in entries
        if e.entry_date < before_date
    ]
    if not rows:
        return pd.DataFrame(
            columns=["entry_date", "opening", "delivered", "closing", "wasted", "consumption"]
        )
    df = pd.DataFrame(rows).sort_values("entry_date").reset_index(drop=True)
    return df


def compute_causal_features_for_date(
    history_df: pd.DataFrame,
    target_date: date,
    shelf_life_days: int,
    weather: dict,
    holiday_ctx: dict,
) -> dict | None:
    """Compute strictly causal features for `target_date` using only rows with entry_date < target_date.

    Returns dict with `consumption_features`, `waste_base_features`, `mean_14d`, `latest_closing`,
    or None if fewer than 1 row exists.
    """
    past = history_df[history_df["entry_date"] < target_date].sort_values("entry_date")
    if past.empty:
        return None

    tail_14 = past.tail(14)
    mean_14d = float(tail_14["consumption"].mean())
    scale = max(mean_14d, 1e-3)

    last_row = past.iloc[-1]
    lag1_val = float(last_row["consumption"])
    lag1_norm = lag1_val / scale

    lag7_date = target_date - timedelta(days=7)
    lag7_match = past[past["entry_date"] == lag7_date]
    if not lag7_match.empty:
        lag7_norm = float(lag7_match.iloc[-1]["consumption"]) / scale
    elif len(past) >= 7:
        lag7_norm = float(past.iloc[-7]["consumption"]) / scale
    else:
        lag7_norm = lag1_norm

    tail_7 = past.tail(7)
    roll7_norm_vals = tail_7["consumption"].astype(float) / scale
    roll7_mean_norm = float(roll7_norm_vals.mean())
    roll7_std_norm = float(roll7_norm_vals.std(ddof=0)) if len(roll7_norm_vals) >= 2 else 0.0

    dow = target_date.weekday()
    is_weekend = 1 if dow >= 5 else 0
    h_type_code = HOLIDAY_TYPE_MAP.get(str(holiday_ctx.get("type", "none")), 0)
    is_bakrid = 1 if holiday_ctx.get("is_bakrid") else 0
    d_next = holiday_ctx.get("days_to_next_holiday")
    days_to_next = min(30, int(d_next)) if d_next is not None else 30

    temp_max = float(weather.get("temp_max")) if weather.get("temp_max") is not None else 30.0
    precip = float(weather.get("precipitation")) if weather.get("precipitation") is not None else 0.0
    heavy_rain = 1 if (weather.get("heavy_rain") or precip > 10.0) else 0
    sl_bucket = shelf_life_bucket(int(shelf_life_days))

    cons_feats = {
        "lag_1_norm": lag1_norm,
        "lag_7_norm": lag7_norm,
        "roll7_mean_norm": roll7_mean_norm,
        "roll7_std_norm": roll7_std_norm,
        "dow": dow,
        "is_weekend": is_weekend,
        "holiday_type_code": h_type_code,
        "is_bakrid": is_bakrid,
        "days_to_next_holiday": days_to_next,
        "temp_max": temp_max,
        "precipitation": precip,
        "heavy_rain": heavy_rain,
        "shelf_life_bucket": sl_bucket,
    }

    last_cons = max(float(last_row["consumption"]), 1e-3)
    last_waste = float(last_row["wasted"])
    last_closing = float(last_row["closing"])
    yesterday_waste_ratio = last_waste / last_cons

    w_ratios = tail_7["wasted"].astype(float) / np.maximum(tail_7["consumption"].astype(float), 1e-3)
    roll7_waste_ratio = float(w_ratios.mean())
    leftover_ratio = last_closing / last_cons

    waste_base = {
        "yesterday_waste_ratio": yesterday_waste_ratio,
        "roll7_waste_ratio": roll7_waste_ratio,
        "leftover_ratio": leftover_ratio,
        "shelf_life_days": int(shelf_life_days),
        "shelf_life_bucket": sl_bucket,
        "dow": dow,
        "is_weekend": is_weekend,
        "holiday_type_code": h_type_code,
        "is_bakrid": is_bakrid,
        "days_to_next_holiday": days_to_next,
        "temp_max": temp_max,
        "precipitation": precip,
        "heavy_rain": heavy_rain,
    }

    return {
        "consumption_features": cons_feats,
        "waste_base_features": waste_base,
        "mean_14d": mean_14d,
        "scale": scale,
        "latest_closing": last_closing,
        "sigma_14d": float(tail_14["consumption"].astype(float).std(ddof=0)) if len(tail_14) >= 2 else 0.0,
    }


def load_weather_and_holidays_for_range(
    db,
    restaurant,
    start_date: date,
    end_date: date,
) -> tuple[dict[str, dict], dict[str, dict]]:
    """Fetch and cache weather + holidays covering [start_date, end_date]."""
    today_approx = date.today()
    weather_map: dict[str, dict] = {}
    if start_date < today_approx:
        arch_end = min(end_date, today_approx - timedelta(days=1))
        weather_map.update(
            get_archive_weather(
                restaurant.lat,
                restaurant.lon,
                start_date,
                arch_end,
                tz_name=restaurant.timezone,
                db=db,
            )
        )
    if end_date >= today_approx:
        weather_map.update(
            get_forecast_weather(
                restaurant.lat,
                restaurant.lon,
                tz_name=restaurant.timezone,
                forecast_days=7,
                db=db,
            )
        )

    holidays_map: dict[str, dict] = {}
    for yr in range(start_date.year, end_date.year + 2):
        holidays_map.update(get_holidays_for_year(restaurant.country_code, yr, db=db))
    return weather_map, holidays_map


def build_training_dataset(
    db,
    restaurant,
    items: list,
    entries_by_item: dict[int, list],
    min_history_days: int = 14,
) -> pd.DataFrame:
    """Build pooled supervised dataset across all items in `restaurant` with strict causality."""
    all_dates = [e.entry_date for rows in entries_by_item.values() for e in rows]
    if not all_dates:
        return pd.DataFrame()
    min_d, max_d = min(all_dates), max(all_dates)
    weather_map, holidays_map = load_weather_and_holidays_for_range(db, restaurant, min_d, max_d)

    records = []
    for item in items:
        rows = sorted(entries_by_item.get(item.id, []), key=lambda e: e.entry_date)
        if len(rows) <= min_history_days:
            continue
        hist_df = pd.DataFrame(
            [
                {
                    "entry_date": e.entry_date,
                    "opening": float(e.opening),
                    "delivered": float(e.delivered),
                    "closing": float(e.closing),
                    "wasted": float(e.wasted),
                    "consumption": float(e.consumption),
                }
                for e in rows
            ]
        )

        for idx in range(min_history_days, len(rows)):
            target_row = rows[idx]
            t_date = target_row.entry_date
            w = weather_map.get(t_date.isoformat(), {"temp_max": 30.0, "precipitation": 0.0, "heavy_rain": False})
            h_ctx = get_holiday_context(t_date, restaurant.country_code, db=db, holidays_map=holidays_map)
            feats = compute_causal_features_for_date(
                hist_df,
                t_date,
                item.shelf_life_days,
                w,
                h_ctx,
            )
            if feats is None:
                continue

            scale = feats["scale"]
            actual_cons = float(target_row.consumption)
            actual_waste = float(target_row.wasted)

            # Causal expected opening for training waste feature: yesterday's closing (fallback target opening)
            expected_open = max(feats["latest_closing"], 1.0)
            # Placeholder pred_cons_over_opening filled by out-of-sample or causal actual/ma7 during waste training
            rec = {
                "item_id": item.id,
                "item_name": item.name,
                "unit": item.unit,
                "entry_date": t_date,
                "actual_consumption": actual_cons,
                "actual_waste": actual_waste,
                "scale": scale,
                "target_cons_norm": actual_cons / scale,
                "target_waste_norm": actual_waste / scale,
                "expected_open": expected_open,
                "ma7_cons": feats["consumption_features"]["roll7_mean_norm"] * scale,
            }
            rec.update(feats["consumption_features"])
            rec.update(feats["waste_base_features"])
            rec["pred_cons_over_opening"] = rec["ma7_cons"] / expected_open
            records.append(rec)

    return pd.DataFrame(records).sort_values(["entry_date", "item_id"]).reset_index(drop=True)
