"""Today's Prep Plan route (Addendum F2)."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from flask import Blueprint, g, jsonify, request

from backend.auth.access import (
    error_response,
    redact_costs,
    require_restaurant_access,
    require_role,
)
from backend.ml.forecast import predict_for_restaurant
from backend.models import DailyEntry, Item

prep_bp = Blueprint("prep", __name__)


def _today_in_tz(tz_name: str) -> date:
    try:
        return datetime.now(ZoneInfo(tz_name)).date()
    except Exception:
        return datetime.now(timezone.utc).date()


def round_to_unit(value: float, unit: str) -> float:
    """Round quantity to operational unit step: 0.5 for kg, 1 for L/pcs."""
    if value <= 0.0:
        return 0.0
    step = 0.5 if unit == "kg" else 1.0
    return max(0.0, round(round(value / step) * step, 2))


def _prep_reason(
    *,
    target_date: date,
    forecast_today: float,
    waste_adjust: float,
    holiday: dict,
    weather: dict,
    prep_qty: float,
    unit: str,
) -> str:
    day_parts = [target_date.strftime("%A")]
    if holiday.get("is_holiday") and holiday.get("name"):
        day_parts.append(str(holiday["name"]))
    elif weather.get("heavy_rain"):
        day_parts.append("heavy rain")
    else:
        day_parts.append("baseline")
    prefix = " + ".join(day_parts)

    if forecast_today > 0 and waste_adjust > 0:
        pct = max(1, round((waste_adjust / forecast_today) * 100))
        return f"{prefix}, prep {pct}% less than usual waste suggests"
    return f"{prefix}, prep {prep_qty} {unit} for expected demand"


def compute_prep_plan(db, restaurant, target_date: date) -> dict:
    """Compute today's prep quantities and stock shortfalls for a restaurant."""
    forecast_payload = predict_for_restaurant(db=db, restaurant=restaurant, target_date=target_date, persist=False)
    items_by_id = {
        it.id: it
        for it in db.query(Item).filter(Item.restaurant_id == restaurant.id).all()
    }
    yesterday = target_date - timedelta(days=1)

    yesterday_entries = {
        e.item_id: e
        for e in db.query(DailyEntry)
        .filter(
            DailyEntry.restaurant_id == restaurant.id,
            DailyEntry.entry_date == yesterday,
        )
        .all()
    }
    today_entries = {
        e.item_id: e
        for e in db.query(DailyEntry)
        .filter(
            DailyEntry.restaurant_id == restaurant.id,
            DailyEntry.entry_date == target_date,
        )
        .all()
    }

    holiday = forecast_payload.get("holiday") or {}
    weather = forecast_payload.get("weather") or {}
    plan_items: list[dict] = []

    for pred in forecast_payload.get("predictions", []):
        item_id = int(pred["item_id"])
        item = items_by_id.get(item_id)
        shelf_life = int(pred.get("shelf_life_days") or (item.shelf_life_days if item else 1))
        unit = str(pred.get("unit") or (item.unit if item else "kg"))

        y_entry = yesterday_entries.get(item_id)
        t_entry = today_entries.get(item_id)
        prev_closing = 0.0 if shelf_life <= 1 else (float(y_entry.closing) if y_entry else 0.0)
        delivered_today = float(t_entry.delivered) if t_entry else 0.0
        usable_stock = round(max(0.0, prev_closing + delivered_today), 2)

        raw_forecast = pred.get("predicted_consumption")
        if raw_forecast is None or pred.get("model") == "not_enough_data":
            plan_items.append(
                {
                    "item_id": item_id,
                    "item_name": pred["item_name"],
                    "unit": unit,
                    "shelf_life_days": shelf_life,
                    "model": pred.get("model", "not_enough_data"),
                    "forecast_today": None,
                    "waste_adjust": None,
                    "prep_qty": None,
                    "usable_stock": usable_stock,
                    "shortfall": None,
                    "reason": pred.get("message") or "Not enough data yet",
                    "message": pred.get("message") or "Not enough data yet",
                }
            )
            continue

        forecast_today = round(max(0.0, float(raw_forecast)), 2)
        raw_waste = max(0.0, float(pred.get("predicted_waste") or 0.0))
        waste_adjust = round(min(raw_waste, 0.30 * forecast_today), 2)
        prep_qty = round_to_unit(max(0.0, forecast_today - waste_adjust), unit)
        shortfall = round(max(0.0, prep_qty - usable_stock), 2)

        plan_items.append(
            {
                "item_id": item_id,
                "item_name": pred["item_name"],
                "unit": unit,
                "shelf_life_days": shelf_life,
                "model": pred["model"],
                "forecast_today": forecast_today,
                "waste_adjust": waste_adjust,
                "prep_qty": prep_qty,
                "usable_stock": usable_stock,
                "shortfall": shortfall,
                "reason": _prep_reason(
                    target_date=target_date,
                    forecast_today=forecast_today,
                    waste_adjust=waste_adjust,
                    holiday=holiday,
                    weather=weather,
                    prep_qty=prep_qty,
                    unit=unit,
                ),
                "message": None,
            }
        )

    return {
        "restaurant_id": restaurant.id,
        "date": target_date.isoformat(),
        "weather": weather,
        "holiday": holiday,
        "items": plan_items,
    }


@prep_bp.get("/api/restaurants/<int:rid>/prep-plan")
@require_role("owner", "manager")
@require_restaurant_access("rid")
def get_prep_plan(rid: int):
    date_str = request.args.get("date")
    if date_str:
        try:
            target_date = date.fromisoformat(date_str.strip())
        except ValueError:
            return error_response("VALIDATION_ERROR", "Invalid 'date' (YYYY-MM-DD).", 400)
    else:
        target_date = _today_in_tz(g.restaurant.timezone)

    payload = compute_prep_plan(g.db, g.restaurant, target_date)
    return jsonify(redact_costs(payload, g.current_user.role)), 200
