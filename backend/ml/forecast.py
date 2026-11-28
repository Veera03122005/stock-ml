"""Consumption & waste forecasting service using pooled XGBoost + ma7 + history rule."""

from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
import joblib
import pandas as pd

from backend.config import Config
from backend.db import SessionLocal
from backend.external.holidays import get_holiday_context
from backend.external.weather import get_weather_for_date
from backend.ml.features import (
    CONSUMPTION_FEATURES,
    build_item_history_series,
    compute_causal_features_for_date,
)
from backend.ml.waste import predict_waste_for_item
from backend.ml.units import format_qty, round_display_qty
from backend.models import DailyEntry, Insight, Item, Prediction, Restaurant

_CONS_MODEL_CACHE = None


def load_consumption_model(models_dir: Path | None = None):
    global _CONS_MODEL_CACHE
    path = (models_dir or Config.MODELS_DIR) / "consumption_xgb.joblib"
    if not path.is_file():
        return None
    if _CONS_MODEL_CACHE is None:
        _CONS_MODEL_CACHE = joblib.load(path)
    return _CONS_MODEL_CACHE


def _today_in_tz(tz_name: str) -> date:
    try:
        return datetime.now(ZoneInfo(tz_name)).date()
    except Exception:
        return datetime.now(timezone.utc).date()


def predict_for_restaurant(
    db,
    restaurant: Restaurant,
    target_date: date,
    models_dir: Path | None = None,
    persist: bool = True,
) -> dict:
    """Predict consumption and waste per active item for (restaurant, target_date)."""
    today_tz = _today_in_tz(restaurant.timezone)
    has_pending_today = (
        db.query(DailyEntry)
        .filter(
            DailyEntry.restaurant_id == restaurant.id,
            DailyEntry.entry_date == today_tz,
            DailyEntry.status == "submitted",
        )
        .first()
        is not None
    )

    weather = get_weather_for_date(
        restaurant.lat,
        restaurant.lon,
        target_date,
        tz_name=restaurant.timezone,
        db=db,
    )
    holiday_ctx = get_holiday_context(target_date, restaurant.country_code, db=db)

    items = (
        db.query(Item)
        .filter(Item.restaurant_id == restaurant.id, Item.is_active.is_(True))
        .order_by(Item.id.asc())
        .all()
    )

    cons_model = load_consumption_model(models_dir)
    results = []
    predictions_changed = False

    for item in items:
        approved_rows = (
            db.query(DailyEntry)
            .filter(
                DailyEntry.restaurant_id == restaurant.id,
                DailyEntry.item_id == item.id,
                DailyEntry.entry_date < target_date,
                DailyEntry.status == "approved",
            )
            .order_by(DailyEntry.entry_date.asc())
            .all()
        )
        pending_today_rows = (
            db.query(DailyEntry)
            .filter(
                DailyEntry.restaurant_id == restaurant.id,
                DailyEntry.item_id == item.id,
                DailyEntry.entry_date == today_tz,
                DailyEntry.entry_date < target_date,
                DailyEntry.status == "submitted",
            )
            .all()
        )
        approved_days = len(approved_rows)
        usable_rows = approved_rows + pending_today_rows
        history_df = build_item_history_series(usable_rows, target_date)

        causal = compute_causal_features_for_date(
            history_df,
            target_date,
            item.shelf_life_days,
            weather,
            holiday_ctx,
        )

        if approved_days < 7 or history_df.empty or causal is None:
            model_name = "none"
            pred_cons = None
            pred_waste = None
            prep_less_qty = None
            prep_less_text = None
            message = "Not enough data yet"
            sigma = 0.0
            latest_closing = 0.0
        elif approved_days < 14 or cons_model is None:
            model_name = "ma7"
            tail = history_df.tail(7)
            pred_cons = round(max(0.0, float(tail["consumption"].mean())), 2)
            pred_waste, _ = predict_waste_for_item(
                approved_days=min(approved_days, 13),
                history_df=history_df,
                waste_base_features=causal["waste_base_features"],
                predicted_consumption=pred_cons,
                scale=causal["scale"],
                latest_closing=causal["latest_closing"],
                models_dir=models_dir,
            )
            prep_less_qty = round(min(pred_waste or 0.0, 0.30 * pred_cons), 2)
            prep_less_text = f"Prep about {format_qty(prep_less_qty, item.unit, step_half_kg=True)} {item.unit} less {item.name} tomorrow"
            message = None
            sigma = round(causal["sigma_14d"], 3)
            latest_closing = causal["latest_closing"]
        else:
            X_c = pd.DataFrame([causal["consumption_features"]])[CONSUMPTION_FEATURES]
            pred_ratio = float(cons_model.predict(X_c)[0])
            pred_cons = round(max(0.0, pred_ratio * causal["scale"]), 2)
            pred_waste, waste_model_used = predict_waste_for_item(
                approved_days=approved_days,
                history_df=history_df,
                waste_base_features=causal["waste_base_features"],
                predicted_consumption=pred_cons,
                scale=causal["scale"],
                latest_closing=causal["latest_closing"],
                models_dir=models_dir,
            )
            model_name = "xgb_pooled" if waste_model_used == "xgb_pooled" else "xgb_pooled"
            prep_less_qty = round(min(pred_waste or 0.0, 0.30 * pred_cons), 2)
            prep_less_text = f"Prep about {format_qty(prep_less_qty, item.unit, step_half_kg=True)} {item.unit} less {item.name} tomorrow"
            message = None
            sigma = round(causal["sigma_14d"], 3)
            latest_closing = causal["latest_closing"]

        if persist:
            for kind, val in (("consumption", pred_cons), ("waste", pred_waste)):
                val_f = float(val) if val is not None else None
                existing = (
                    db.query(Prediction)
                    .filter(
                        Prediction.restaurant_id == restaurant.id,
                        Prediction.item_id == item.id,
                        Prediction.target_date == target_date,
                        Prediction.kind == kind,
                    )
                    .first()
                )
                if existing:
                    if existing.value != val_f or existing.model != model_name:
                        predictions_changed = True
                    existing.value = val_f
                    existing.model = model_name
                else:
                    predictions_changed = True
                    db.add(
                        Prediction(
                            restaurant_id=restaurant.id,
                            item_id=item.id,
                            target_date=target_date,
                            kind=kind,
                            value=val_f,
                            model=model_name,
                        )
                    )

        results.append(
            {
                "item_id": item.id,
                "item_name": item.name,
                "unit": item.unit,
                "shelf_life_days": item.shelf_life_days,
                "delivery_gap_days": item.delivery_gap_days,
                "cost_per_unit": item.cost_per_unit,
                "approved_days": approved_days,
                "model": model_name,
                "predicted_consumption": pred_cons,
                "predicted_waste": pred_waste,
                "prep_less_qty": prep_less_qty,
                "prep_less_text": prep_less_text,
                "message": message,
                "_sigma": sigma,
                "_latest_closing": latest_closing,
            }
        )

    if persist:
        if predictions_changed:
            db.query(Insight).filter(
                Insight.restaurant_id == restaurant.id,
                Insight.for_date == target_date,
            ).delete(synchronize_session=False)
        db.commit()

    return {
        "restaurant_id": restaurant.id,
        "target_date": target_date.isoformat(),
        "has_pending_today": has_pending_today,
        "weather": weather,
        "holiday": {
            "is_holiday": holiday_ctx["is_holiday"],
            "name": holiday_ctx["name"],
            "type": holiday_ctx["type"],
            "verified": holiday_ctx["verified"],
            "days_to_next_holiday": holiday_ctx["days_to_next_holiday"],
        },
        "predictions": results,
    }


def predict(restaurant_or_id, target_date: date, db=None) -> dict:
    """Convenience entry point matching `predict(restaurant, date)` in PLAN.md A3."""
    own_session = db is None
    session = db if db is not None else SessionLocal()
    try:
        if isinstance(restaurant_or_id, int):
            restaurant = session.query(Restaurant).filter(Restaurant.id == restaurant_or_id).first()
        elif isinstance(restaurant_or_id, str):
            restaurant = session.query(Restaurant).filter(Restaurant.name == restaurant_or_id).first()
        else:
            restaurant = restaurant_or_id
        if not restaurant:
            raise ValueError(f"Restaurant not found: {restaurant_or_id}")
        return predict_for_restaurant(session, restaurant, target_date, persist=False)
    finally:
        if own_session:
            session.close()
