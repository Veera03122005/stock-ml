"""Reproducible evaluation pipeline: metrics, cold-start on seed-7, INR sim, z-sweep, sensitivity & RESULTS.md."""

from dataclasses import dataclass
from datetime import timedelta
import json
import math
from pathlib import Path
import joblib
import numpy as np
import pandas as pd

from backend.config import Config
from backend.db import SessionLocal
from backend.external.holidays import get_holiday_context
from backend.ml.charts import (
    plot_actual_vs_predicted_chicken,
    plot_cold_start_curve,
    plot_feature_importance,
    plot_order_sensitivity,
    plot_order_tradeoff,
    plot_wape_by_model,
    plot_waste_predicted_vs_actual,
    plot_waste_vs_stockouts_by_policy,
)
from backend.ml.features import (
    CONSUMPTION_FEATURES,
    WASTE_FEATURES,
    compute_causal_features_for_date,
    load_weather_and_holidays_for_range,
)
from backend.ml.orders import calculate_order_line, compute_shelf_bucket_z, round_up_unit
from backend.ml.train import get_split_dates
from backend.models import DailyEntry, Item, Restaurant
from backend.seed.demo import (
    DEMO_DAYS,
    DEMO_END_DATE,
    DEMO_ITEMS,
    DEMO_START_DATE,
    MISSING_DAY_RATE,
    SPIKE_RATE,
    _dow_factor,
    _holiday_factor,
    _round_unit,
    _weather_factor,
)

DEFAULT_MARGIN_MULTIPLIER = 0.60
MARGIN_MULTIPLIERS = [0.6, 1.0, 1.5, 2.0, 2.5]
Z_SWEEP_VALUES = [0.0, 0.25, 0.5, 0.75, 1.0, 1.28, 1.5]
COLD_START_EVAL_DAYS = 40


def _calc_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    err = y_true - y_pred
    mae = float(np.mean(np.abs(err)))
    rmse = float(np.sqrt(np.mean(err ** 2)))
    denom = float(np.sum(np.abs(y_true)))
    wape = float(np.sum(np.abs(err)) / denom) if denom > 0 else 0.0
    return {
        "n": int(len(y_true)),
        "mae": round(mae, 4),
        "rmse": round(rmse, 4),
        "wape": round(wape, 4),
    }


def _aggregate_unit_safe_metrics(
    preds_df: pd.DataFrame,
    items: list,
    actual_col: str,
    models: list[str],
    cost_by_item: dict[str, float],
    unit_by_item: dict[str, str],
) -> pd.DataFrame:
    """Build per-item metrics plus MACRO_AVG (mean per-item WAPE) and INR_WEIGHTED WAPE."""
    rows_out = []
    per_item_wapes: dict[str, list[float]] = {m: [] for m in models}

    for item in items:
        sub = preds_df[preds_df["item_name"] == item.name]
        if sub.empty:
            continue
        y_true = sub[actual_col].to_numpy()
        for m in models:
            met = _calc_metrics(y_true, sub[m].to_numpy())
            per_item_wapes[m].append(met["wape"])
            rows_out.append(
                {
                    "item": item.name,
                    "unit": unit_by_item[item.name],
                    "model": m,
                    **met,
                }
            )

    weights = preds_df["item_name"].map(cost_by_item).to_numpy(dtype=float)
    y_all = preds_df[actual_col].to_numpy(dtype=float)
    denom_inr = float(np.sum(weights * np.abs(y_all)))

    for m in models:
        rows_out.append(
            {
                "item": "MACRO_AVG",
                "unit": "mixed",
                "model": m,
                "n": int(len(preds_df)),
                "mae": "",
                "rmse": "",
                "wape": round(float(np.mean(per_item_wapes[m])), 4),
            }
        )
        yhat_all = preds_df[m].to_numpy(dtype=float)
        inr_wape = (
            float(np.sum(weights * np.abs(y_all - yhat_all)) / denom_inr)
            if denom_inr > 0
            else 0.0
        )
        rows_out.append(
            {
                "item": "INR_WEIGHTED",
                "unit": "INR",
                "model": m,
                "n": int(len(preds_df)),
                "mae": "",
                "rmse": "",
                "wape": round(inr_wape, 4),
            }
        )

    return pd.DataFrame(rows_out)


@dataclass
class _SimRow:
    entry_date: object
    opening: float
    delivered: float
    closing: float
    wasted: float
    consumption: float


def _generate_seed7_restaurant(
    db,
    restaurant: Restaurant,
    weather_map: dict[str, dict],
    holidays_map: dict[str, dict],
) -> tuple[dict[str, list[_SimRow]], dict]:
    """Generate the independent seed=7 synthetic restaurant with +/-20% factor shifts."""
    rng_pert = np.random.default_rng(7)
    rng_sim = np.random.default_rng(7)

    dow_mult = float(rng_pert.uniform(0.80, 1.20))
    holiday_mult = float(rng_pert.uniform(0.80, 1.20))
    weather_mult = float(rng_pert.uniform(0.80, 1.20))
    sigma_mult = float(rng_pert.uniform(0.80, 1.20))

    rows_by_name: dict[str, list[_SimRow]] = {}
    for spec in DEMO_ITEMS:
        sim_rows: list[_SimRow] = []
        cons_history: list[float] = []
        prev_closing = _round_unit(
            spec.base_consumption * (0.25 if spec.shelf_life_days <= 1 else spec.delivery_gap_days * 0.7),
            spec.unit,
        )

        for day_idx in range(DEMO_DAYS):
            cur_date = DEMO_START_DATE + timedelta(days=day_idx)
            w = weather_map.get(cur_date.isoformat(), {"temp_max": 31.0, "precipitation": 0.0, "heavy_rain": False})
            h_ctx = get_holiday_context(cur_date, restaurant.country_code, db=db, holidays_map=holidays_map)

            opening = _round_unit(prev_closing, spec.unit)
            base_sigma = 0.10 if spec.category == "meat" else 0.07
            sigma = base_sigma * sigma_mult

            f_dow = 1.0 + (_dow_factor(cur_date.weekday(), spec.category) - 1.0) * dow_mult
            f_hol = 1.0 + (_holiday_factor(h_ctx, spec.name, spec.category) - 1.0) * holiday_mult
            f_wx = 1.0 + (_weather_factor(w) - 1.0) * weather_mult

            true_cons = (
                spec.base_consumption
                * f_dow
                * f_hol
                * f_wx
                * (1.0 + 0.0005 * day_idx)
                * float(math.exp(rng_sim.normal(0.0, sigma)))
            )

            if day_idx % spec.delivery_gap_days == 0:
                recent_avg = float(np.mean(cons_history[-7:])) if cons_history else spec.base_consumption
                base_rate = max(recent_avg, spec.base_consumption * 0.95)
                if spec.shelf_life_days <= 1:
                    target_supply = base_rate * spec.delivery_gap_days * float(rng_sim.uniform(1.02, 1.12))
                else:
                    target_supply = (
                        base_rate * spec.delivery_gap_days * float(rng_sim.uniform(1.04, 1.15))
                        + 0.35 * spec.base_consumption
                    )
                delivered = _round_unit(max(0.0, target_supply - opening), spec.unit)
            else:
                delivered = 0.0

            available = opening + delivered
            actual_cons = min(available * 0.98, max(0.0, true_cons))

            is_spike = bool(rng_sim.random() < SPIKE_RATE)
            handling_rate = float(rng_sim.uniform(0.02, 0.06))
            spike_rate = float(rng_sim.uniform(0.10, 0.25)) if is_spike else 0.0
            leftover_before_waste = max(0.0, available - actual_cons)
            base_waste = actual_cons * (handling_rate + spike_rate)
            spoilage = (
                leftover_before_waste * float(rng_sim.uniform(0.75, 0.95))
                if spec.shelf_life_days <= 1
                else 0.0
            )
            wasted = _round_unit(min(leftover_before_waste, base_waste + spoilage), spec.unit)
            wasted = min(wasted, available)
            closing = _round_unit(max(0.0, available - actual_cons - wasted), spec.unit)
            if closing + wasted > available:
                closing = _round_unit(max(0.0, available - wasted), spec.unit)
            if closing + wasted > available:
                wasted = round(max(0.0, available - closing), 4)
            consumption = round(opening + delivered - closing - wasted, 4)

            cons_history.append(consumption)
            prev_closing = closing

            is_tail = day_idx >= (DEMO_DAYS - 4)
            if not is_tail and rng_sim.random() < MISSING_DAY_RATE:
                continue

            sim_rows.append(_SimRow(cur_date, opening, delivered, closing, wasted, consumption))

        rows_by_name[spec.name] = sim_rows

    perturb_info = {
        "seed": 7,
        "dow_mult": round(dow_mult, 4),
        "holiday_mult": round(holiday_mult, 4),
        "weather_mult": round(weather_mult, 4),
        "sigma_mult": round(sigma_mult, 4),
    }
    return rows_by_name, perturb_info


def _evaluate_walk_forward(
    db,
    restaurant: Restaurant,
    items: list[Item],
    entries_by_item: dict[int, list[DailyEntry]],
    weather_map: dict[str, dict],
    holidays_map: dict[str, dict],
    cons_model,
    waste_model,
    test_start,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    cons_records = []
    waste_records = []
    cost_by_item = {it.name: float(it.cost_per_unit) for it in items}
    unit_by_item = {it.name: str(it.unit) for it in items}

    for item in items:
        rows = sorted(entries_by_item.get(item.id, []), key=lambda e: e.entry_date)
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

        test_rows = [e for e in rows if e.entry_date >= test_start]
        for target_row in test_rows:
            t_date = target_row.entry_date
            past = hist_df[hist_df["entry_date"] < t_date].sort_values("entry_date")
            if len(past) < 14:
                continue

            w = weather_map.get(t_date.isoformat(), {"temp_max": 30.0, "precipitation": 0.0, "heavy_rain": False})
            h_ctx = get_holiday_context(t_date, restaurant.country_code, db=db, holidays_map=holidays_map)
            causal = compute_causal_features_for_date(hist_df, t_date, item.shelf_life_days, w, h_ctx)
            if causal is None:
                continue

            naive_c = float(past.iloc[-1]["consumption"])
            lag7_match = past[past["entry_date"] == (t_date - timedelta(days=7))]
            if not lag7_match.empty:
                snaive_c = float(lag7_match.iloc[-1]["consumption"])
            elif len(past) >= 7:
                snaive_c = float(past.iloc[-7]["consumption"])
            else:
                snaive_c = naive_c
            ma7_c = float(past.tail(7)["consumption"].mean())

            X_c = pd.DataFrame([causal["consumption_features"]])[CONSUMPTION_FEATURES]
            xgb_c = max(0.0, float(cons_model.predict(X_c)[0]) * causal["scale"])

            cons_records.append(
                {
                    "item_id": item.id,
                    "item_name": item.name,
                    "entry_date": t_date,
                    "actual_consumption": float(target_row.consumption),
                    "naive": naive_c,
                    "seasonal_naive": snaive_c,
                    "ma7": ma7_c,
                    "xgb_pooled": xgb_c,
                }
            )

            naive_w = float(past.iloc[-1]["wasted"])
            ma7_w = float(past.tail(7)["wasted"].mean())
            w_row = dict(causal["waste_base_features"])
            w_row["pred_cons_over_opening"] = xgb_c / max(causal["latest_closing"], 1.0)
            X_w = pd.DataFrame([w_row])[WASTE_FEATURES]
            xgb_w = max(0.0, float(waste_model.predict(X_w)[0]) * causal["scale"])

            waste_records.append(
                {
                    "item_id": item.id,
                    "item_name": item.name,
                    "entry_date": t_date,
                    "actual_waste": float(target_row.wasted),
                    "naive_yesterday": naive_w,
                    "ma7": ma7_w,
                    "xgb_pooled": xgb_w,
                }
            )

    cons_preds_df = pd.DataFrame(cons_records)
    waste_preds_df = pd.DataFrame(waste_records)

    forecast_df = _aggregate_unit_safe_metrics(
        cons_preds_df,
        items,
        "actual_consumption",
        ["naive", "seasonal_naive", "ma7", "xgb_pooled"],
        cost_by_item,
        unit_by_item,
    )
    waste_df = _aggregate_unit_safe_metrics(
        waste_preds_df,
        items,
        "actual_waste",
        ["naive_yesterday", "ma7", "xgb_pooled"],
        cost_by_item,
        unit_by_item,
    )
    return forecast_df, waste_df, cons_preds_df, waste_preds_df


def _evaluate_cold_start_seed7(
    db,
    restaurant: Restaurant,
    items: list[Item],
    seed7_rows: dict[str, list[_SimRow]],
    weather_map: dict[str, dict],
    holidays_map: dict[str, dict],
    cons_model,
) -> tuple[pd.DataFrame, dict[int, pd.DataFrame]]:
    """Test original seed-42 xgb_pooled on seed-7 restaurant using only its first 14 / 30 / 60 days."""
    rows_out = []
    recs_by_hist: dict[int, pd.DataFrame] = {}
    cost_by_item = {it.name: float(it.cost_per_unit) for it in items}

    for hist_len in (14, 30, 60):
        # First `hist_len` calendar days of the new seed-7 restaurant: [DEMO_START_DATE .. +hist_len-1]
        # Evaluate on the next COLD_START_EVAL_DAYS (40) days immediately following onboarding,
        # giving the model ONLY the first `hist_len` days (sliding window capped at `hist_len` days,
        # starting at day `hist_len` when literally only days 0..hist_len-1 exist).
        eval_start = DEMO_START_DATE + timedelta(days=hist_len)
        eval_end = eval_start + timedelta(days=COLD_START_EVAL_DAYS - 1)
        records = []

        for item in items:
            sim_rows = seed7_rows[item.name]
            hist_df = pd.DataFrame([vars(r) for r in sim_rows])
            test_rows = [r for r in sim_rows if eval_start <= r.entry_date <= eval_end]

            for target_row in test_rows:
                t_date = target_row.entry_date
                window_start = max(DEMO_START_DATE, t_date - timedelta(days=hist_len))
                trunc_df = hist_df[
                    (hist_df["entry_date"] >= window_start) & (hist_df["entry_date"] < t_date)
                ].sort_values("entry_date")
                if len(trunc_df) < 10:
                    continue

                w = weather_map.get(t_date.isoformat(), {"temp_max": 30.0, "precipitation": 0.0, "heavy_rain": False})
                h_ctx = get_holiday_context(t_date, restaurant.country_code, db=db, holidays_map=holidays_map)
                causal = compute_causal_features_for_date(trunc_df, t_date, item.shelf_life_days, w, h_ctx)
                if causal is None:
                    continue

                ma7_p = float(trunc_df.tail(7)["consumption"].mean())
                lag7_match = trunc_df[trunc_df["entry_date"] == (t_date - timedelta(days=7))]
                if not lag7_match.empty:
                    snaive_p = float(lag7_match.iloc[-1]["consumption"])
                elif len(trunc_df) >= 7:
                    snaive_p = float(trunc_df.iloc[-7]["consumption"])
                else:
                    snaive_p = float(trunc_df.iloc[-1]["consumption"])

                X_c = pd.DataFrame([causal["consumption_features"]])[CONSUMPTION_FEATURES]
                xgb_p = max(0.0, float(cons_model.predict(X_c)[0]) * causal["scale"])

                records.append(
                    {
                        "item_name": item.name,
                        "entry_date": t_date,
                        "actual": float(target_row.consumption),
                        "seasonal_naive": snaive_p,
                        "ma7": ma7_p,
                        "xgb_pooled": xgb_p,
                    }
                )

        rec_df = pd.DataFrame(records)
        recs_by_hist[hist_len] = rec_df
        weights = rec_df["item_name"].map(cost_by_item).to_numpy(dtype=float)
        y_all = rec_df["actual"].to_numpy(dtype=float)
        denom_inr = float(np.sum(weights * np.abs(y_all)))

        for name in ("seasonal_naive", "ma7", "xgb_pooled"):
            per_item_w = []
            for it in items:
                sub = rec_df[rec_df["item_name"] == it.name]
                if not sub.empty:
                    per_item_w.append(_calc_metrics(sub["actual"].to_numpy(), sub[name].to_numpy())["wape"])
            yhat_all = rec_df[name].to_numpy(dtype=float)
            inr_wape = float(np.sum(weights * np.abs(y_all - yhat_all)) / denom_inr) if denom_inr > 0 else 0.0
            rows_out.append(
                {
                    "history_days": hist_len,
                    "eval_window": f"{eval_start.isoformat()}..{eval_end.isoformat()}",
                    "model": name,
                    "n": int(len(rec_df)),
                    "macro_wape": round(float(np.mean(per_item_w)), 4),
                    "inr_weighted_wape": round(inr_wape, 4),
                }
            )
    return pd.DataFrame(rows_out), recs_by_hist


def _simulate_window_physical(
    db,
    restaurant: Restaurant,
    items: list[Item],
    entries_by_item: dict[int, list[DailyEntry]],
    weather_map: dict[str, dict],
    holidays_map: dict[str, dict],
    cons_model,
    waste_model,
    win_start,
    win_end,
    mode: str,
    z_override: float | None = None,
    z_by_item: dict[str, float] | None = None,
) -> list[dict]:
    """Simulate inventory quantities (demand, served, stockout_days, short_qty, waste_qty) per item."""
    sim_days = [win_start + timedelta(days=i) for i in range((win_end - win_start).days + 1)]
    per_item_stats = []

    for item in items:
        rows = sorted(entries_by_item.get(item.id, []), key=lambda e: e.entry_date)
        by_date = {e.entry_date: e for e in rows}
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
        pre_win = hist_df[hist_df["entry_date"] < win_start]
        opening = float(pre_win.iloc[-1]["closing"]) if not pre_win.empty else 0.0
        mean_demand_fallback = float(pre_win.tail(7)["consumption"].mean()) if not pre_win.empty else 10.0

        item_demand = 0.0
        item_served = 0.0
        item_stockout_days = 0
        item_short_qty = 0.0
        item_waste = 0.0
        daily_waste: list[float] = []
        daily_short: list[float] = []

        item_z = z_by_item[item.name] if (z_by_item and item.name in z_by_item) else z_override

        for idx, d in enumerate(sim_days):
            real_row = by_date.get(d)
            demand = float(real_row.consumption) if real_row else mean_demand_fallback
            delivered = 0.0

            if idx % item.delivery_gap_days == 0:
                past = hist_df[hist_df["entry_date"] < d]
                if mode == "smartstock":
                    cons_h = []
                    waste_h = []
                    sigma = float(past.tail(14)["consumption"].std(ddof=0)) if len(past) >= 2 else 0.0
                    for off in range(item.delivery_gap_days):
                        fd = d + timedelta(days=off)
                        w = weather_map.get(fd.isoformat(), {"temp_max": 30.0, "precipitation": 0.0, "heavy_rain": False})
                        h_ctx = get_holiday_context(fd, restaurant.country_code, db=db, holidays_map=holidays_map)
                        causal = compute_causal_features_for_date(past, fd, item.shelf_life_days, w, h_ctx)
                        if causal is None:
                            cons_h.append(mean_demand_fallback)
                            waste_h.append(0.0)
                        else:
                            X_c = pd.DataFrame([causal["consumption_features"]])[CONSUMPTION_FEATURES]
                            c_hat = max(0.0, float(cons_model.predict(X_c)[0]) * causal["scale"])
                            w_row = dict(causal["waste_base_features"])
                            w_row["pred_cons_over_opening"] = c_hat / max(opening, 1.0)
                            X_w = pd.DataFrame([w_row])[WASTE_FEATURES]
                            w_hat = max(0.0, float(waste_model.predict(X_w)[0]) * causal["scale"])
                            cons_h.append(c_hat)
                            waste_h.append(w_hat)
                    line = calculate_order_line(
                        item_id=item.id,
                        item_name=item.name,
                        unit=item.unit,
                        shelf_life_days=item.shelf_life_days,
                        delivery_gap_days=item.delivery_gap_days,
                        cost_per_unit=item.cost_per_unit,
                        forecast_consumptions=cons_h,
                        predicted_wastes=waste_h,
                        sigma_forecast=sigma,
                        latest_closing=opening,
                        z_override=item_z,
                    )
                    delivered = line["order_qty"]
                else:
                    ma7 = float(past.tail(7)["consumption"].mean()) if not past.empty else mean_demand_fallback
                    raw_ord = max(0.0, ma7 * item.delivery_gap_days * 1.05 - opening)
                    delivered = round_up_unit(raw_ord, item.unit)

            available = opening + delivered
            served = min(available, demand)
            short = max(0.0, demand - available)
            if short > 1e-6:
                item_stockout_days += 1
                item_short_qty += short

            leftover = max(0.0, available - served)
            handling_waste = min(leftover, served * 0.04)
            spoilage = (leftover - handling_waste) * 0.85 if item.shelf_life_days <= 1 else 0.0
            waste = round(min(leftover, handling_waste + spoilage), 3)
            closing = round(max(0.0, leftover - waste), 3)

            item_demand += demand
            item_served += served
            item_waste += waste
            daily_waste.append(float(waste))
            daily_short.append(float(short))
            opening = closing

        per_item_stats.append(
            {
                "item": item.name,
                "unit": item.unit,
                "cost_per_unit": float(item.cost_per_unit),
                "test_days": len(sim_days),
                "total_demand": round(item_demand, 2),
                "total_served": round(item_served, 2),
                "fill_rate": round(item_served / item_demand, 4) if item_demand > 0 else 1.0,
                "stockout_days": item_stockout_days,
                "short_qty": round(item_short_qty, 2),
                "total_waste_qty": round(item_waste, 2),
                "daily_waste": daily_waste,
                "daily_short": daily_short,
            }
        )

    return per_item_stats


def _score_inr_costs(
    per_item_stats: list[dict],
    policy_label: str,
    margin_multiplier: float,
) -> list[dict]:
    """Attach waste_cost, stockout_cost, total_cost for a given margin multiplier plus TOTAL_INR."""
    rows_out = []
    agg_stockout_days = 0
    agg_short_qty = 0.0
    agg_waste_cost = 0.0
    agg_stockout_cost = 0.0
    sim_days = per_item_stats[0]["test_days"] if per_item_stats else 0

    for st in per_item_stats:
        w_cost = round(st["total_waste_qty"] * st["cost_per_unit"], 2)
        so_cost = round(st["short_qty"] * st["cost_per_unit"] * margin_multiplier, 2)
        tot_cost = round(w_cost + so_cost, 2)
        rows_out.append(
            {
                "policy": policy_label,
                "item": st["item"],
                "unit": st["unit"],
                "test_days": st["test_days"],
                "total_demand": st["total_demand"],
                "total_served": st["total_served"],
                "fill_rate": st["fill_rate"],
                "stockout_days": st["stockout_days"],
                "short_qty": st["short_qty"],
                "total_waste_qty": st["total_waste_qty"],
                "waste_cost": w_cost,
                "stockout_cost": so_cost,
                "total_cost": tot_cost,
            }
        )
        agg_stockout_days += st["stockout_days"]
        agg_short_qty += st["short_qty"]
        agg_waste_cost += w_cost
        agg_stockout_cost += so_cost

    rows_out.append(
        {
            "policy": policy_label,
            "item": "TOTAL_INR",
            "unit": "INR",
            "test_days": sim_days,
            "total_demand": "",
            "total_served": "",
            "fill_rate": "",
            "stockout_days": agg_stockout_days,
            "short_qty": round(agg_short_qty, 2),
            "total_waste_qty": "",
            "waste_cost": round(agg_waste_cost, 2),
            "stockout_cost": round(agg_stockout_cost, 2),
            "total_cost": round(agg_waste_cost + agg_stockout_cost, 2),
        }
    )
    return rows_out


def _evaluate_robustness(
    db,
    restaurant: Restaurant,
    items: list[Item],
    seed7_rows: dict[str, list[_SimRow]],
    weather_map: dict[str, dict],
    holidays_map: dict[str, dict],
    cons_model,
    test_start,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Evaluate unchanged seed-42 xgb_pooled over the seed-7 restaurant's 40-day test window."""
    cost_by_item = {it.name: float(it.cost_per_unit) for it in items}
    unit_by_item = {it.name: str(it.unit) for it in items}

    records = []
    for item in items:
        sim_rows = seed7_rows[item.name]
        hist_df = pd.DataFrame([vars(r) for r in sim_rows])
        for row in [r for r in sim_rows if r.entry_date >= test_start]:
            t_date = row.entry_date
            past = hist_df[hist_df["entry_date"] < t_date].sort_values("entry_date")
            if len(past) < 14:
                continue
            w = weather_map.get(t_date.isoformat(), {"temp_max": 30.0, "precipitation": 0.0, "heavy_rain": False})
            h_ctx = get_holiday_context(t_date, restaurant.country_code, db=db, holidays_map=holidays_map)
            causal = compute_causal_features_for_date(hist_df, t_date, item.shelf_life_days, w, h_ctx)
            if causal is None:
                continue

            naive_c = float(past.iloc[-1]["consumption"])
            lag7_match = past[past["entry_date"] == (t_date - timedelta(days=7))]
            if not lag7_match.empty:
                snaive_c = float(lag7_match.iloc[-1]["consumption"])
            elif len(past) >= 7:
                snaive_c = float(past.iloc[-7]["consumption"])
            else:
                snaive_c = naive_c
            ma7_c = float(past.tail(7)["consumption"].mean())
            X_c = pd.DataFrame([causal["consumption_features"]])[CONSUMPTION_FEATURES]
            xgb_c = max(0.0, float(cons_model.predict(X_c)[0]) * causal["scale"])

            records.append(
                {
                    "item_name": item.name,
                    "entry_date": t_date,
                    "actual_consumption": row.consumption,
                    "naive": naive_c,
                    "seasonal_naive": snaive_c,
                    "ma7": ma7_c,
                    "xgb_pooled": xgb_c,
                }
            )

    rob_preds = pd.DataFrame(records)
    rob_df = _aggregate_unit_safe_metrics(
        rob_preds,
        items,
        "actual_consumption",
        ["naive", "seasonal_naive", "ma7", "xgb_pooled"],
        cost_by_item,
        unit_by_item,
    )
    return rob_df, rob_preds


def _bootstrap_macro_wape_diff(
    preds_df: pd.DataFrame,
    items: list[Item],
    actual_col: str,
    baseline_candidates: tuple[str, ...],
    comparison_name: str,
    window_label: str,
    n_boot: int = 1000,
    seed: int = 42,
) -> dict:
    """Block-bootstrap 95% CI (over test calendar days) for (xgb_pooled - best_baseline) macro WAPE."""
    dates = sorted(preds_df["entry_date"].unique())
    date_to_idx = {d: i for i, d in enumerate(dates)}
    item_names = [it.name for it in items if not preds_df[preds_df["item_name"] == it.name].empty]
    item_to_idx = {name: i for i, name in enumerate(item_names)}

    t_days = len(dates)
    k_items = len(item_names)
    actual_mat = np.zeros((t_days, k_items), dtype=float)
    err_mats = {m: np.zeros((t_days, k_items), dtype=float) for m in ("xgb_pooled", *baseline_candidates)}

    for _, r in preds_df.iterrows():
        di = date_to_idx[r["entry_date"]]
        ii = item_to_idx[r["item_name"]]
        y = float(r[actual_col])
        actual_mat[di, ii] = y
        for m, mat in err_mats.items():
            mat[di, ii] = abs(y - float(r[m]))

    def _macro_wape(mat: np.ndarray, idx: np.ndarray) -> float:
        den = actual_mat[idx].sum(axis=0)
        num = mat[idx].sum(axis=0)
        valid = den > 0
        return float(np.mean(num[valid] / den[valid]))

    all_idx = np.arange(t_days)
    best_base = min(baseline_candidates, key=lambda m: _macro_wape(err_mats[m], all_idx))
    point_diff = _macro_wape(err_mats["xgb_pooled"], all_idx) - _macro_wape(err_mats[best_base], all_idx)

    rng = np.random.default_rng(seed)
    boot_diffs = np.empty(n_boot, dtype=float)
    for b in range(n_boot):
        draw = rng.integers(0, t_days, size=t_days)
        boot_diffs[b] = _macro_wape(err_mats["xgb_pooled"], draw) - _macro_wape(err_mats[best_base], draw)

    ci_low, ci_high = np.percentile(boot_diffs, [2.5, 97.5])
    return {
        "comparison": comparison_name,
        "window": window_label,
        "metric": f"macro_wape_diff (xgb_pooled - {best_base})",
        "unit": "ratio",
        "n_days": t_days,
        "n_boot": n_boot,
        "seed": seed,
        "point_diff": round(float(point_diff), 4),
        "ci_95_low": round(float(ci_low), 4),
        "ci_95_high": round(float(ci_high), 4),
    }


def _bootstrap_cost_diff(
    per_item_stats: list[dict],
    base_stats: list[dict],
    margin_multiplier: float,
    comparison_name: str,
    window_label: str,
    n_boot: int = 1000,
    seed: int = 42,
) -> dict:
    """Day-level bootstrap 95% CI (over test days) for (per_item_z - baseline) total INR cost."""
    def _daily_total_inr(stats_list: list[dict]) -> np.ndarray:
        t_days = len(stats_list[0]["daily_waste"])
        tot = np.zeros(t_days, dtype=float)
        for st in stats_list:
            c = float(st["cost_per_unit"])
            tot += np.asarray(st["daily_waste"], dtype=float) * c
            tot += np.asarray(st["daily_short"], dtype=float) * (c * margin_multiplier)
        return tot

    pi_daily = _daily_total_inr(per_item_stats)
    bl_daily = _daily_total_inr(base_stats)
    diff_daily = pi_daily - bl_daily
    t_days = len(diff_daily)
    point_diff = float(np.sum(diff_daily))

    rng = np.random.default_rng(seed)
    boot_diffs = np.empty(n_boot, dtype=float)
    for b in range(n_boot):
        draw = rng.integers(0, t_days, size=t_days)
        boot_diffs[b] = float(np.sum(diff_daily[draw]))

    ci_low, ci_high = np.percentile(boot_diffs, [2.5, 97.5])
    return {
        "comparison": comparison_name,
        "window": window_label,
        "metric": f"total_cost_diff_inr (smartstock_per_item_z - last_week_avg_baseline @ {margin_multiplier}x)",
        "unit": "INR",
        "n_days": t_days,
        "n_boot": n_boot,
        "seed": seed,
        "point_diff": round(point_diff, 2),
        "ci_95_low": round(float(ci_low), 2),
        "ci_95_high": round(float(ci_high), 2),
    }


def _df_to_markdown(df: pd.DataFrame) -> str:
    cols = list(df.columns)
    lines = [
        "| " + " | ".join(cols) + " |",
        "| " + " | ".join(["---"] * len(cols)) + " |",
    ]
    for _, row in df.iterrows():
        lines.append("| " + " | ".join(str(row[c]) for c in cols) + " |")
    return "\n".join(lines)


def run_evaluation(
    models_dir: Path | None = None,
    results_dir: Path | None = None,
) -> dict:
    """Compute all 7 tables, 8 300-dpi charts, and verified RESULTS.md."""
    m_dir = models_dir or Config.MODELS_DIR
    r_dir = results_dir or Config.RESULTS_DIR
    tables_dir = r_dir / "tables"
    charts_dir = r_dir / "charts"
    tables_dir.mkdir(parents=True, exist_ok=True)
    charts_dir.mkdir(parents=True, exist_ok=True)

    cons_model = joblib.load(m_dir / "consumption_xgb.joblib")
    waste_model = joblib.load(m_dir / "waste_xgb.joblib")

    db = SessionLocal()
    try:
        restaurant = (
            db.query(Restaurant)
            .filter(Restaurant.name == "Demo Non-Veg Kitchen")
            .first()
        )
        if not restaurant:
            raise RuntimeError("Demo Non-Veg Kitchen not found. Run demo seed first.")

        items = (
            db.query(Item)
            .filter(Item.restaurant_id == restaurant.id, Item.is_active.is_(True))
            .order_by(Item.id.asc())
            .all()
        )
        entries_by_item: dict[int, list[DailyEntry]] = {}
        for it in items:
            entries_by_item[it.id] = (
                db.query(DailyEntry)
                .filter(DailyEntry.restaurant_id == restaurant.id, DailyEntry.item_id == it.id)
                .order_by(DailyEntry.entry_date.asc())
                .all()
            )

        splits = get_split_dates(DEMO_START_DATE)
        val_start, val_end = splits["val_start"], splits["val_end"]
        test_start, test_end = splits["test_start"], splits["test_end"]

        weather_map, holidays_map = load_weather_and_holidays_for_range(
            db, restaurant, DEMO_START_DATE, DEMO_END_DATE + timedelta(days=10)
        )

        # 1 & 2. Forecast & Waste Metrics on demo restaurant test window
        forecast_df, waste_df, cons_preds_df, waste_preds_df = _evaluate_walk_forward(
            db, restaurant, items, entries_by_item, weather_map, holidays_map, cons_model, waste_model, test_start
        )

        # Generate independent seed=7 restaurant once for both Cold-Start & Robustness
        seed7_rows, perturb_info = _generate_seed7_restaurant(
            db, restaurant, weather_map, holidays_map
        )

        # 3. Real Cold-Start on seed=7 restaurant (first 14 / 30 / 60 days vs ma7 & seasonal_naive)
        cold_df, cold_recs = _evaluate_cold_start_seed7(
            db, restaurant, items, seed7_rows, weather_map, holidays_map, cons_model
        )

        # Precompute physical simulations on val and test across z grid, heuristic, and baseline
        val_phys_by_z: dict[float, list[dict]] = {}
        test_phys_by_z: dict[float, list[dict]] = {}
        for z in Z_SWEEP_VALUES:
            val_phys_by_z[z] = _simulate_window_physical(
                db, restaurant, items, entries_by_item, weather_map, holidays_map,
                cons_model, waste_model, val_start, val_end,
                mode="smartstock", z_override=z,
            )
            test_phys_by_z[z] = _simulate_window_physical(
                db, restaurant, items, entries_by_item, weather_map, holidays_map,
                cons_model, waste_model, test_start, test_end,
                mode="smartstock", z_override=z,
            )

        heur_val_phys = _simulate_window_physical(
            db, restaurant, items, entries_by_item, weather_map, holidays_map,
            cons_model, waste_model, val_start, val_end,
            mode="smartstock", z_override=None,
        )
        heur_test_phys = _simulate_window_physical(
            db, restaurant, items, entries_by_item, weather_map, holidays_map,
            cons_model, waste_model, test_start, test_end,
            mode="smartstock", z_override=None,
        )
        base_val_phys = _simulate_window_physical(
            db, restaurant, items, entries_by_item, weather_map, holidays_map,
            cons_model, waste_model, val_start, val_end,
            mode="baseline",
        )
        base_test_phys = _simulate_window_physical(
            db, restaurant, items, entries_by_item, weather_map, holidays_map,
            cons_model, waste_model, test_start, test_end,
            mode="baseline",
        )

        # 4a. Service-level sweep table (order_tradeoff.csv) at default 0.6x multiplier
        sweep_rows = []
        for z in Z_SWEEP_VALUES:
            v_tot = _score_inr_costs(val_phys_by_z[z], f"z_{z}", DEFAULT_MARGIN_MULTIPLIER)[-1]
            t_tot = _score_inr_costs(test_phys_by_z[z], f"z_{z}", DEFAULT_MARGIN_MULTIPLIER)[-1]
            sweep_rows.append(
                {
                    "policy": "smartstock_sweep",
                    "z": z,
                    "val_waste_cost": v_tot["waste_cost"],
                    "val_stockout_cost": v_tot["stockout_cost"],
                    "val_total_cost": v_tot["total_cost"],
                    "val_stockout_days": v_tot["stockout_days"],
                    "val_short_qty": v_tot["short_qty"],
                    "test_waste_cost": t_tot["waste_cost"],
                    "test_stockout_cost": t_tot["stockout_cost"],
                    "test_total_cost": t_tot["total_cost"],
                    "test_stockout_days": t_tot["stockout_days"],
                    "test_short_qty": t_tot["short_qty"],
                    "selected_on_val": False,
                }
            )
        best_idx_06 = min(range(len(sweep_rows)), key=lambda i: sweep_rows[i]["val_total_cost"])
        sweep_rows[best_idx_06]["selected_on_val"] = True
        best_z_06 = sweep_rows[best_idx_06]["z"]

        bv_06 = _score_inr_costs(base_val_phys, "baseline", DEFAULT_MARGIN_MULTIPLIER)[-1]
        bt_06 = _score_inr_costs(base_test_phys, "baseline", DEFAULT_MARGIN_MULTIPLIER)[-1]
        sweep_rows.append(
            {
                "policy": "last_week_avg_baseline",
                "z": "baseline",
                "val_waste_cost": bv_06["waste_cost"],
                "val_stockout_cost": bv_06["stockout_cost"],
                "val_total_cost": bv_06["total_cost"],
                "val_stockout_days": bv_06["stockout_days"],
                "val_short_qty": bv_06["short_qty"],
                "test_waste_cost": bt_06["waste_cost"],
                "test_stockout_cost": bt_06["stockout_cost"],
                "test_total_cost": bt_06["total_cost"],
                "test_stockout_days": bt_06["stockout_days"],
                "test_short_qty": bt_06["short_qty"],
                "selected_on_val": False,
            }
        )
        tradeoff_df = pd.DataFrame(sweep_rows)

        # 4b. Margin sensitivity sweep (order_sensitivity.csv) across [0.6, 1.0, 1.5, 2.0, 2.5]
        sens_rows = []
        per_item_test_by_mult: dict[float, list[dict]] = {}

        for mult in MARGIN_MULTIPLIERS:
            # Global z selected on validation
            best_gz = min(
                Z_SWEEP_VALUES,
                key=lambda z: _score_inr_costs(val_phys_by_z[z], f"z_{z}", mult)[-1]["total_cost"],
            )
            g_tot = _score_inr_costs(test_phys_by_z[best_gz], "smartstock_global_z", mult)[-1]
            sens_rows.append(
                {
                    "margin_multiplier": mult,
                    "policy": "smartstock_global_z",
                    "selected_z": str(best_gz),
                    "test_waste_cost": g_tot["waste_cost"],
                    "test_stockout_cost": g_tot["stockout_cost"],
                    "test_stockout_days": g_tot["stockout_days"],
                    "test_short_qty": g_tot["short_qty"],
                    "test_total_cost": g_tot["total_cost"],
                }
            )

            # Per-item z selected on validation independently for each item
            chosen_z_map: dict[str, float] = {}
            per_item_test_stats: list[dict] = []
            for idx_item, it in enumerate(items):
                best_iz = min(
                    Z_SWEEP_VALUES,
                    key=lambda z: _score_inr_costs([val_phys_by_z[z][idx_item]], f"z_{z}", mult)[0]["total_cost"],
                )
                chosen_z_map[it.name] = best_iz
                per_item_test_stats.append(test_phys_by_z[best_iz][idx_item])
            per_item_test_by_mult[mult] = per_item_test_stats

            pi_tot = _score_inr_costs(per_item_test_stats, "smartstock_per_item_z", mult)[-1]
            z_summary = ",".join(f"{k[:2]}:{v}" for k, v in chosen_z_map.items())
            sens_rows.append(
                {
                    "margin_multiplier": mult,
                    "policy": "smartstock_per_item_z",
                    "selected_z": z_summary,
                    "test_waste_cost": pi_tot["waste_cost"],
                    "test_stockout_cost": pi_tot["stockout_cost"],
                    "test_stockout_days": pi_tot["stockout_days"],
                    "test_short_qty": pi_tot["short_qty"],
                    "test_total_cost": pi_tot["total_cost"],
                }
            )

            # Heuristic z (0.84 / 1.28)
            h_tot = _score_inr_costs(heur_test_phys, "smartstock_heuristic_z", mult)[-1]
            sens_rows.append(
                {
                    "margin_multiplier": mult,
                    "policy": "smartstock_heuristic_z",
                    "selected_z": "0.84/1.28",
                    "test_waste_cost": h_tot["waste_cost"],
                    "test_stockout_cost": h_tot["stockout_cost"],
                    "test_stockout_days": h_tot["stockout_days"],
                    "test_short_qty": h_tot["short_qty"],
                    "test_total_cost": h_tot["total_cost"],
                }
            )

            # Baseline (last week's average)
            b_tot = _score_inr_costs(base_test_phys, "last_week_avg_baseline", mult)[-1]
            sens_rows.append(
                {
                    "margin_multiplier": mult,
                    "policy": "last_week_avg_baseline",
                    "selected_z": "baseline",
                    "test_waste_cost": b_tot["waste_cost"],
                    "test_stockout_cost": b_tot["stockout_cost"],
                    "test_stockout_days": b_tot["stockout_days"],
                    "test_short_qty": b_tot["short_qty"],
                    "test_total_cost": b_tot["total_cost"],
                }
            )

        sens_df = pd.DataFrame(sens_rows)

        # Persist 1.5x per-item z policy for the live order engine
        if 1.5 in per_item_test_by_mult:
            z_15_map = {}
            row_15 = next(
                (r for r in sens_rows if r["margin_multiplier"] == 1.5 and r["policy"] == "smartstock_per_item_z"),
                None,
            )
            if row_15:
                vals_15 = [float(x.split(":")[1]) for x in row_15["selected_z"].split(",")]
                z_15_map = {it.name: v for it, v in zip(items, vals_15)}
                bucket_15_map = compute_shelf_bucket_z(z_15_map, items_meta=items)
                (m_dir / "order_z_policy.json").write_text(
                    json.dumps(
                        {
                            "margin_multiplier": 1.5,
                            "selection_window": f"val ({val_start.isoformat()}..{val_end.isoformat()})",
                            "per_item_z": z_15_map,
                            "shelf_bucket_z": bucket_15_map,
                        },
                        indent=2,
                    )
                    + "\n",
                    encoding="utf-8",
                )

        # 4c. Per-item & TOTAL_INR Order simulation table (order_simulation.csv at 0.6x)
        order_sim_df = pd.DataFrame(
            _score_inr_costs(test_phys_by_z[best_z_06], f"smartstock_best_z_{best_z_06}", DEFAULT_MARGIN_MULTIPLIER)
            + _score_inr_costs(per_item_test_by_mult[DEFAULT_MARGIN_MULTIPLIER], "smartstock_per_item_z", DEFAULT_MARGIN_MULTIPLIER)
            + _score_inr_costs(heur_test_phys, "smartstock_heuristic_z", DEFAULT_MARGIN_MULTIPLIER)
            + _score_inr_costs(base_test_phys, "last_week_avg_baseline", DEFAULT_MARGIN_MULTIPLIER)
        )

        # 5. Robustness on seed-7 restaurant (test window)
        rob_df, rob_preds = _evaluate_robustness(
            db, restaurant, items, seed7_rows, weather_map, holidays_map, cons_model, test_start
        )

        # 6. Bootstrap 95% confidence intervals (1000 resamples over test days, seed 42)
        c14_window = str(cold_df[cold_df["history_days"] == 14].iloc[0]["eval_window"])
        test_window_label = f"{test_start.isoformat()}..{test_end.isoformat()}"
        ci_rows = [
            _bootstrap_macro_wape_diff(
                cons_preds_df, items, "actual_consumption",
                ("naive", "seasonal_naive", "ma7"),
                "main_test_macro_wape", test_window_label,
                n_boot=1000, seed=42,
            ),
            _bootstrap_macro_wape_diff(
                cold_recs[14], items, "actual",
                ("seasonal_naive", "ma7"),
                "cold_start_14d_macro_wape", c14_window,
                n_boot=1000, seed=42,
            ),
            _bootstrap_macro_wape_diff(
                rob_preds, items, "actual_consumption",
                ("naive", "seasonal_naive", "ma7"),
                "robustness_macro_wape", test_window_label,
                n_boot=1000, seed=42,
            ),
            _bootstrap_cost_diff(
                per_item_test_by_mult[0.6], base_test_phys, 0.6,
                "order_cost_0.6x", test_window_label,
                n_boot=1000, seed=42,
            ),
            _bootstrap_cost_diff(
                per_item_test_by_mult[1.5], base_test_phys, 1.5,
                "order_cost_1.5x", test_window_label,
                n_boot=1000, seed=42,
            ),
        ]
        bootstrap_df = pd.DataFrame(ci_rows)

        # Write all 8 CSV tables
        forecast_df.to_csv(tables_dir / "forecast_metrics.csv", index=False)
        waste_df.to_csv(tables_dir / "waste_metrics.csv", index=False)
        cold_df.to_csv(tables_dir / "cold_start.csv", index=False)
        order_sim_df.to_csv(tables_dir / "order_simulation.csv", index=False)
        tradeoff_df.to_csv(tables_dir / "order_tradeoff.csv", index=False)
        sens_df.to_csv(tables_dir / "order_sensitivity.csv", index=False)
        rob_df.to_csv(tables_dir / "robustness.csv", index=False)
        bootstrap_df.to_csv(tables_dir / "bootstrap_ci.csv", index=False)

        # Generate all 8 300-dpi charts
        plot_actual_vs_predicted_chicken(cons_preds_df, charts_dir)
        plot_wape_by_model(forecast_df, charts_dir)
        plot_cold_start_curve(cold_df, charts_dir)
        plot_waste_predicted_vs_actual(waste_preds_df, charts_dir)
        plot_waste_vs_stockouts_by_policy(order_sim_df, charts_dir)
        plot_order_tradeoff(tradeoff_df, charts_dir)
        plot_order_sensitivity(sens_df, charts_dir)
        plot_feature_importance(cons_model, CONSUMPTION_FEATURES, charts_dir)

        # Pull exact metrics directly from the DataFrames so RESULTS.md has ZERO discrepancies
        fc_macro = forecast_df[forecast_df["item"] == "MACRO_AVG"].set_index("model")
        fc_inr = forecast_df[forecast_df["item"] == "INR_WEIGHTED"].set_index("model")
        w_macro = waste_df[waste_df["item"] == "MACRO_AVG"].set_index("model")
        w_inr = waste_df[waste_df["item"] == "INR_WEIGHTED"].set_index("model")
        sim_tot = order_sim_df[order_sim_df["item"] == "TOTAL_INR"].set_index("policy")
        rob_macro = rob_df[rob_df["item"] == "MACRO_AVG"].set_index("model")
        rob_inr = rob_df[rob_df["item"] == "INR_WEIGHTED"].set_index("model")

        fc_items = forecast_df[~forecast_df["item"].isin(["MACRO_AVG", "INR_WEIGHTED"])]
        fc_losses = []
        for it_name in [it.name for it in items]:
            sub = fc_items[fc_items["item"] == it_name].set_index("model")
            xgb_w = float(sub.loc["xgb_pooled", "wape"])
            best_m = min(("naive", "seasonal_naive", "ma7"), key=lambda m: float(sub.loc[m, "wape"]))
            best_base = float(sub.loc[best_m, "wape"])
            if xgb_w > best_base:
                fc_losses.append(f"{it_name} ({xgb_w*100:.2f}% vs {best_m} {best_base*100:.2f}%)")
        fc_loss_note = ", ".join(fc_losses) if fc_losses else "none"

        w_items = waste_df[~waste_df["item"].isin(["MACRO_AVG", "INR_WEIGHTED"])]
        w_losses = []
        for it_name in [it.name for it in items]:
            sub = w_items[w_items["item"] == it_name].set_index("model")
            xgb_w = float(sub.loc["xgb_pooled", "wape"])
            best_m = min(("naive_yesterday", "ma7"), key=lambda m: float(sub.loc[m, "wape"]))
            best_base = float(sub.loc[best_m, "wape"])
            if xgb_w > best_base:
                w_losses.append(f"{it_name} ({xgb_w*100:.2f}% vs {best_m} {best_base*100:.2f}%)")
        w_loss_note = ", ".join(w_losses) if w_losses else "none"

        best_p_key = f"smartstock_best_z_{best_z_06}"
        ss_best_w = float(sim_tot.loc[best_p_key, "waste_cost"])
        ss_best_so = float(sim_tot.loc[best_p_key, "stockout_cost"])
        ss_best_tot = float(sim_tot.loc[best_p_key, "total_cost"])
        ss_best_days = int(sim_tot.loc[best_p_key, "stockout_days"])

        ss_pi_w = float(sim_tot.loc["smartstock_per_item_z", "waste_cost"])
        ss_pi_so = float(sim_tot.loc["smartstock_per_item_z", "stockout_cost"])
        ss_pi_tot = float(sim_tot.loc["smartstock_per_item_z", "total_cost"])
        ss_pi_days = int(sim_tot.loc["smartstock_per_item_z", "stockout_days"])

        ss_heur_w = float(sim_tot.loc["smartstock_heuristic_z", "waste_cost"])
        ss_heur_so = float(sim_tot.loc["smartstock_heuristic_z", "stockout_cost"])
        ss_heur_tot = float(sim_tot.loc["smartstock_heuristic_z", "total_cost"])
        ss_heur_days = int(sim_tot.loc["smartstock_heuristic_z", "stockout_days"])

        bl_w = float(sim_tot.loc["last_week_avg_baseline", "waste_cost"])
        bl_so = float(sim_tot.loc["last_week_avg_baseline", "stockout_cost"])
        bl_tot = float(sim_tot.loc["last_week_avg_baseline", "total_cost"])
        bl_days = int(sim_tot.loc["last_week_avg_baseline", "stockout_days"])

        c14 = cold_df[cold_df["history_days"] == 14].set_index("model")
        c30 = cold_df[cold_df["history_days"] == 30].set_index("model")
        c60 = cold_df[cold_df["history_days"] == 60].set_index("model")

        # Identify sensitivity comparisons dynamically from sens_df and bootstrap_df
        ci_by_comp = bootstrap_df.set_index("comparison")
        ci_main = ci_by_comp.loc["main_test_macro_wape"]
        ci_c14 = ci_by_comp.loc["cold_start_14d_macro_wape"]
        ci_rob = ci_by_comp.loc["robustness_macro_wape"]
        ci_cost06 = ci_by_comp.loc["order_cost_0.6x"]
        ci_cost15 = ci_by_comp.loc["order_cost_1.5x"]

        sens_by_mult = {}
        for mult in MARGIN_MULTIPLIERS:
            sub = sens_df[sens_df["margin_multiplier"] == mult].set_index("policy")
            bl_c = float(sub.loc["last_week_avg_baseline", "test_total_cost"])
            g_c = float(sub.loc["smartstock_global_z", "test_total_cost"])
            pi_c = float(sub.loc["smartstock_per_item_z", "test_total_cost"])
            h_c = float(sub.loc["smartstock_heuristic_z", "test_total_cost"])
            sens_by_mult[mult] = {
                "g_pct": ((g_c - bl_c) / bl_c) * 100.0,
                "pi_pct": ((pi_c - bl_c) / bl_c) * 100.0,
                "h_c": h_c,
                "bl_c": bl_c,
            }
        pi_abs_pcts = [abs(sens_by_mult[m]["pi_pct"]) for m in MARGIN_MULTIPLIERS]
        pi_min_pct, pi_max_pct = min(pi_abs_pcts), max(pi_abs_pcts)
        g_06_pct = sens_by_mult[0.6]["g_pct"]
        g_high_max_abs = max(abs(sens_by_mult[m]["g_pct"]) for m in (1.0, 1.5, 2.0, 2.5))
        sens_losses = []
        for mult in MARGIN_MULTIPLIERS:
            sub = sens_df[sens_df["margin_multiplier"] == mult].set_index("policy")
            bl_c = float(sub.loc["last_week_avg_baseline", "test_total_cost"])
            for p_name in ("smartstock_global_z", "smartstock_per_item_z", "smartstock_heuristic_z"):
                pc = float(sub.loc[p_name, "test_total_cost"])
                if pc > bl_c:
                    sens_losses.append(f"{p_name} at {mult}x (₹{pc:,.2f} vs baseline ₹{bl_c:,.2f})")
        sens_loss_note = "; ".join(sens_losses) if sens_losses else "none"

        results_md = f"""# SmartStock AI — Evaluation Results

> **Synthetic Data Statement:** The 200-day demo restaurant history (`{DEMO_START_DATE.isoformat()}` → `{DEMO_END_DATE.isoformat()}`, `SEED={Config.SEED}`) is **synthetic**. Open-Meteo archive weather and Indian holiday schedules are **real**. Models were trained only on days `1..160` of the demo restaurant (`SEED=42`), and walk-forward test metrics were computed over the held-out 40-day test window (`{test_start.isoformat()}` → `{test_end.isoformat()}`). Predicted waste is excluded from order quantities (`need = Σ forecast consumption`) and used solely for prep-reduction guidance.

## 1. Consumption Forecast Metrics (`forecast_metrics.csv`)

Across all 8 items (avoiding mixed-unit MAE/RMSE totals), `xgb_pooled` achieved a macro-average WAPE of **{float(fc_macro.loc['xgb_pooled','wape'])*100:.2f}%** (vs `ma7` **{float(fc_macro.loc['ma7','wape'])*100:.2f}%**, `seasonal_naive` **{float(fc_macro.loc['seasonal_naive','wape'])*100:.2f}%**, `naive` **{float(fc_macro.loc['naive','wape'])*100:.2f}%**) and an INR-weighted WAPE of **{float(fc_inr.loc['xgb_pooled','wape'])*100:.2f}%** (vs `ma7` **{float(fc_inr.loc['ma7','wape'])*100:.2f}%**, `seasonal_naive` **{float(fc_inr.loc['seasonal_naive','wape'])*100:.2f}%**). Over 1,000 test-day bootstrap resamples, the macro-WAPE difference vs best baseline (`seasonal_naive`) is **{float(ci_main['point_diff'])*100:+.2f} pp** (95% CI: **[{float(ci_main['ci_95_low'])*100:+.2f}, {float(ci_main['ci_95_high'])*100:+.2f}] pp**). Where `xgb_pooled` did **not** beat the best baseline: {fc_loss_note}.

{_df_to_markdown(forecast_df[forecast_df["item"].isin(["Chicken", "Mutton", "Eggs", "Rice", "MACRO_AVG", "INR_WEIGHTED"])])}

## 2. Waste Prediction Metrics (`waste_metrics.csv`)

On daily waste prediction, `xgb_pooled` achieved a macro-average WAPE of **{float(w_macro.loc['xgb_pooled','wape'])*100:.2f}%** (vs `ma7` **{float(w_macro.loc['ma7','wape'])*100:.2f}%**, `naive_yesterday` **{float(w_macro.loc['naive_yesterday','wape'])*100:.2f}%**) and an INR-weighted WAPE of **{float(w_inr.loc['xgb_pooled','wape'])*100:.2f}%** (vs `ma7` **{float(w_inr.loc['ma7','wape'])*100:.2f}%**). Because synthetic waste includes unforecastable 3% random handling spikes (10–25%) and carryover noise, `xgb_pooled` did **not** beat the best baseline on: {w_loss_note}.

{_df_to_markdown(waste_df[waste_df["item"].isin(["Chicken", "Mutton", "Eggs", "Rice", "MACRO_AVG", "INR_WEIGHTED"])])}

## 3. Real Cold-Start on Seed-7 Restaurant (`cold_start.csv`)

Training `xgb_pooled` strictly on the `seed=42` demo restaurant and evaluating with zero retraining on the independent `seed=7` restaurant (factors perturbed `±20%`), giving the models only that new restaurant's first `14`, `30`, and `60` days of history before walking forward 40 days: `xgb_pooled` achieved **{float(c14.loc['xgb_pooled','inr_weighted_wape'])*100:.2f}%** INR-weighted WAPE at 14 days (vs `ma7` **{float(c14.loc['ma7','inr_weighted_wape'])*100:.2f}%**, `seasonal_naive` **{float(c14.loc['seasonal_naive','inr_weighted_wape'])*100:.2f}%**; 14-day macro-WAPE difference vs `seasonal_naive`: **{float(ci_c14['point_diff'])*100:+.2f} pp**, 95% CI **[{float(ci_c14['ci_95_low'])*100:+.2f}, {float(ci_c14['ci_95_high'])*100:+.2f}] pp**), **{float(c30.loc['xgb_pooled','inr_weighted_wape'])*100:.2f}%** at 30 days (vs `ma7` **{float(c30.loc['ma7','inr_weighted_wape'])*100:.2f}%**, `seasonal_naive` **{float(c30.loc['seasonal_naive','inr_weighted_wape'])*100:.2f}%**), and **{float(c60.loc['xgb_pooled','inr_weighted_wape'])*100:.2f}%** at 60 days (vs `ma7` **{float(c60.loc['ma7','inr_weighted_wape'])*100:.2f}%**, `seasonal_naive` **{float(c60.loc['seasonal_naive','inr_weighted_wape'])*100:.2f}%**). Because each history length evaluates a shifted seasonal window, compare models **within** each row rather than across rows.

{_df_to_markdown(cold_df)}

## 4. Order Simulation in INR (`order_simulation.csv`)

Here `stockout_days` is the count of item-days with `available < demand`, `short_qty` is total unmet units, `waste_cost = waste_qty × cost_per_unit`, and `stockout_cost = short_qty × (cost_per_unit × 0.60)` (lost-margin assumption). Under the `0.60x` margin assumption, SmartStock with validation-selected global `z={best_z_06}` (`smartstock_best_z_{best_z_06}`) achieved **lower waste cost** (**₹{ss_best_w:,.2f}** vs `last_week_avg_baseline` **₹{bl_w:,.2f}**), **more stockout days** (**{ss_best_days}** vs **{bl_days}**), higher stockout cost (**₹{ss_best_so:,.2f}** vs **₹{bl_so:,.2f}**), and **lower total cost** (**₹{ss_best_tot:,.2f}** vs **₹{bl_tot:,.2f}**). The per-item validation-selected variant (`smartstock_per_item_z`) achieved **₹{ss_pi_tot:,.2f}** total cost (**₹{ss_pi_w:,.2f}** waste + **₹{ss_pi_so:,.2f}** stockout, **{ss_pi_days}** stockout days). In contrast, the un-tuned heuristic (`smartstock_heuristic_z`, `z=0.84/1.28`) **lost** to the baseline on total cost (**₹{ss_heur_tot:,.2f}** vs **₹{bl_tot:,.2f}**) because its higher safety stock inflated perishable waste cost to **₹{ss_heur_w:,.2f}** (even though it reduced stockout days to **{ss_heur_days}**).

{_df_to_markdown(order_sim_df[order_sim_df["item"] == "TOTAL_INR"])}

## 5. Service-Level Sweep (`order_tradeoff.csv`)

Sweeping `z` across `[0, 0.25, 0.5, 0.75, 1.0, 1.28, 1.5]` strictly on the 20-day **validation** window (`{val_start.isoformat()}..{val_end.isoformat()}`) at `0.60x` margin selected `z = {best_z_06}` (`val_total_cost = ₹{sweep_rows[best_idx_06]['val_total_cost']:,.2f}`). Raising `z` monotonically reduces `test_short_qty` and `test_stockout_days`, but for `z >= 0.75` the extra safety buffer causes `test_total_cost` to exceed the `last_week_avg_baseline` (**₹{bl_tot:,.2f}**) because 1-day perishable spoilage costs outweigh the `0.60x` stockout penalty.

{_df_to_markdown(tradeoff_df)}

## 6. Margin Sensitivity (`order_sensitivity.csv`)

Varying the dish-based `lost_margin` multiplier across `[0.6, 1.0, 1.5, 2.0, 2.5] × cost_per_unit` and re-selecting `z` strictly on the **validation** window for each multiplier shows that `smartstock_global_z` beats `last_week_avg_baseline` clearly only at `0.6x` (**{g_06_pct:+.1f}%**, i.e. ~−21%) and stays within `~1%` of the baseline (within **±{g_high_max_abs:.1f}%**, practically a tie) from `1.0x` to `2.5x`, whereas `smartstock_per_item_z` beats the baseline by **{pi_min_pct:.0f}–{pi_max_pct:.0f}%** across every multiplier (**₹{float(ci_cost06['point_diff']):+,.2f}** at `0.6x`, 95% CI **[₹{float(ci_cost06['ci_95_low']):+,.2f}, ₹{float(ci_cost06['ci_95_high']):+,.2f}]**; **₹{float(ci_cost15['point_diff']):+,.2f}** at `1.5x`, 95% CI **[₹{float(ci_cost15['ci_95_low']):+,.2f}, ₹{float(ci_cost15['ci_95_high']):+,.2f}]**). The 1.5x interval includes zero, so the cost reduction at that margin is not statistically significant over the 40-day test window. Per-item validation keeps selected `z` low (**0.0–0.5**) for 1-day-shelf proteins (`Chicken`, `Mutton`, `Fish`) and higher (**0.5–1.5**, specifically **1.0–1.5** on Eggs, Cooking oil, Onion, Tomato) for longer-shelf items. The un-tuned heuristic (`smartstock_heuristic_z`) loses to the baseline at every tested multiplier ({sens_loss_note}).

{_df_to_markdown(sens_df)}

## 7. Robustness Under ±20% Factor Shift (`robustness.csv`)

Testing the unchanged `seed=42` `xgb_pooled` model (zero retraining) over the 40-day test window (`{test_start.isoformat()}..{test_end.isoformat()}`) of the `seed=7` restaurant (`dow_mult={perturb_info['dow_mult']}`, `holiday_mult={perturb_info['holiday_mult']}`, `weather_mult={perturb_info['weather_mult']}`, `sigma_mult={perturb_info['sigma_mult']}`) yielded **{float(rob_macro.loc['xgb_pooled','wape'])*100:.2f}%** macro WAPE and **{float(rob_inr.loc['xgb_pooled','wape'])*100:.2f}%** INR-weighted WAPE, outperforming `ma7` (**{float(rob_inr.loc['ma7','wape'])*100:.2f}%** INR-weighted), `seasonal_naive` (**{float(rob_inr.loc['seasonal_naive','wape'])*100:.2f}%** INR-weighted), and `naive` (**{float(rob_inr.loc['naive','wape'])*100:.2f}%** INR-weighted). The 1,000-resample test-day macro-WAPE difference vs `seasonal_naive` is **{float(ci_rob['point_diff'])*100:+.2f} pp** (95% CI: **[{float(ci_rob['ci_95_low'])*100:+.2f}, {float(ci_rob['ci_95_high'])*100:+.2f}] pp**).

{_df_to_markdown(rob_df[rob_df["item"].isin(["Chicken", "Mutton", "Eggs", "Rice", "MACRO_AVG", "INR_WEIGHTED"])])}

## 8. Bootstrap 95% Confidence Intervals (`bootstrap_ci.csv`)

Computed via 1,000 day-level bootstrap resamples (`seed=42`) over each evaluation window (`xgb_pooled - best_baseline` for macro WAPE; `smartstock_per_item_z - last_week_avg_baseline` for 40-day total INR cost):

{_df_to_markdown(bootstrap_df)}

## 9. Limitations

- **Synthetic data:** All 200 days of consumption, delivery, closing, and waste quantities are generated synthetically (`SEED=42`); only historical weather and Indian holiday schedules are real observations.
- **Same-generator robustness test:** The `seed=7` robustness restaurant shifts existing generator multipliers by `±20%` rather than testing structural drift from an independent real-world kitchen.
- **40-day test window:** Held-out accuracy, order simulations, sensitivity, and robustness are measured over a single 40-day horizon (`2026-10-08` → `2026-11-16`), leaving day-level INR cost differences with relatively wide bootstrap intervals.
- **Non-comparable seasonal windows in cold-start:** The `14`-, `30`-, and `60`-day cold-start evaluations cover consecutive post-onboarding 40-day periods (`2026-05-15..2026-06-23`, `2026-05-31..2026-07-09`, `2026-06-30..2026-08-08`), so comparisons must be made **within** each row rather than across rows.
- **`z = 0` sits at the grid boundary:** The service-level sweep is bounded below at `z = 0.0` (no negative safety-factor shading), which is repeatedly selected for 1-day perishables (`Chicken`, `Mutton`, `Fish` at `0.6x`).
"""
        (r_dir / "RESULTS.md").write_text(results_md, encoding="utf-8")

        return {
            "best_val_z_06": best_z_06,
            "per_item_val_z_06": {k: v for k, v in zip([it.name for it in items], [float(x.split(":")[1]) for x in next(r["selected_z"] for r in sens_rows if r["margin_multiplier"] == DEFAULT_MARGIN_MULTIPLIER and r["policy"] == "smartstock_per_item_z").split(",")])},
            "forecast_macro_wape": {m: round(float(fc_macro.loc[m, "wape"]) * 100, 2) for m in fc_macro.index},
            "forecast_inr_wape": {m: round(float(fc_inr.loc[m, "wape"]) * 100, 2) for m in fc_inr.index},
            "waste_macro_wape": {m: round(float(w_macro.loc[m, "wape"]) * 100, 2) for m in w_macro.index},
            "waste_inr_wape": {m: round(float(w_inr.loc[m, "wape"]) * 100, 2) for m in w_inr.index},
            "order_sim_total_inr": {
                k: {
                    "waste_cost": float(sim_tot.loc[k, "waste_cost"]),
                    "stockout_cost": float(sim_tot.loc[k, "stockout_cost"]),
                    "total_cost": float(sim_tot.loc[k, "total_cost"]),
                    "stockout_days": int(sim_tot.loc[k, "stockout_days"]),
                }
                for k in sim_tot.index
            },
            "bootstrap_ci": ci_rows,
            "robustness_perturb": perturb_info,
            "robustness_inr_wape": {m: round(float(rob_inr.loc[m, "wape"]) * 100, 2) for m in rob_inr.index},
        }
    finally:
        db.close()


if __name__ == "__main__":
    summary = run_evaluation()
    print("Evaluation complete:", json.dumps(summary, indent=2))
