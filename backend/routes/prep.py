"""Today's Prep Plan route (Addendum F2)."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import json
from zoneinfo import ZoneInfo

from flask import Blueprint, g, jsonify, request
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from backend.auth.access import (
    error_response,
    redact_costs,
    require_restaurant_access,
    require_role,
)
from backend.ml.forecast import predict_for_restaurant
from backend.ml.units import format_qty, round_display_qty
from backend.models import DailyEntry, ExternalCache, Item

prep_bp = Blueprint("prep", __name__)


def _today_in_tz(tz_name: str) -> date:
    try:
        return datetime.now(ZoneInfo(tz_name)).date()
    except Exception:
        return datetime.now(timezone.utc).date()


def round_to_unit(value: float, unit: str) -> float | int:
    """Round quantity to operational unit step: 0.5 for kg, 1 for L/pcs without trailing .0."""
    res = round_display_qty(max(0.0, float(value)), unit, step_half_kg=True)
    return 0 if res is None else res


def _prep_reason(
    *,
    target_date: date,
    forecast_today: float,
    waste_adjust: float,
    holiday: dict,
    weather: dict,
    prep_qty: float | int,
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
        pct = max(1, round((float(waste_adjust) / float(forecast_today)) * 100))
        return f"{prefix}, prep {pct}% less than usual waste suggests"
    return f"{prefix}, prep {format_qty(prep_qty, unit, step_half_kg=True)} {unit} for expected demand"


def compute_prep_plan(db, restaurant, target_date: date) -> dict:
    """Compute today's prep quantities and delivery-aware stock shortfalls for a restaurant."""
    forecast_payload = predict_for_restaurant(db=db, restaurant=restaurant, target_date=target_date, persist=False)
    items_by_id = {
        it.id: it
        for it in db.query(Item).filter(Item.restaurant_id == restaurant.id).all()
    }
    yesterday = target_date - timedelta(days=1)

    latest_closing_by_item: dict[int, float] = {}
    for e in (
        db.query(DailyEntry)
        .filter(
            DailyEntry.restaurant_id == restaurant.id,
            DailyEntry.entry_date < target_date,
        )
        .order_by(DailyEntry.entry_date.desc())
        .all()
    ):
        if e.item_id not in latest_closing_by_item:
            latest_closing_by_item[e.item_id] = float(e.closing)
    today_entries = {
        e.item_id: e
        for e in db.query(DailyEntry)
        .filter(
            DailyEntry.restaurant_id == restaurant.id,
            DailyEntry.entry_date == target_date,
        )
        .all()
    }
    last_prior_deliv_map = {
        item_id: max_dt
        for item_id, max_dt in db.query(DailyEntry.item_id, func.max(DailyEntry.entry_date))
        .filter(
            DailyEntry.restaurant_id == restaurant.id,
            DailyEntry.entry_date < target_date,
            DailyEntry.delivered > 0,
        )
        .group_by(DailyEntry.item_id)
        .all()
    }

    holiday = forecast_payload.get("holiday") or {}
    weather = forecast_payload.get("weather") or {}
    plan_items: list[dict] = []

    for pred in forecast_payload.get("predictions", []):
        item_id = int(pred["item_id"])
        item = items_by_id.get(item_id)
        shelf_life = int(pred.get("shelf_life_days") or (item.shelf_life_days if item else 1))
        gap = max(1, int(item.delivery_gap_days if item else 1))
        unit = str(pred.get("unit") or (item.unit if item else "kg"))

        t_entry = today_entries.get(item_id)
        prev_closing = 0.0 if shelf_life <= 1 else latest_closing_by_item.get(item_id, 0.0)
        delivered_today = float(t_entry.delivered) if t_entry else 0.0
        usable_stock = round_display_qty(max(0.0, prev_closing + delivered_today), unit)

        last_prior_deliv = last_prior_deliv_map.get(item_id)
        delivery_due_today = True if gap <= 1 else (
            last_prior_deliv is None or (target_date - last_prior_deliv).days >= gap
        )
        has_today_delivered = t_entry is not None and t_entry.delivered is not None
        delivery_not_entered = bool(delivery_due_today and not has_today_delivered)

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
                    "delivery_not_entered": delivery_not_entered,
                    "shortfall_message": "Delivery not entered yet" if delivery_not_entered else None,
                    "reason": pred.get("message") or "Not enough data yet",
                    "message": pred.get("message") or "Not enough data yet",
                }
            )
            continue

        forecast_today = round_display_qty(max(0.0, float(raw_forecast)), unit)
        raw_waste = max(0.0, float(pred.get("predicted_waste") or 0.0))
        waste_adjust = round_display_qty(min(raw_waste, 0.30 * float(forecast_today)), unit)
        prep_qty = round_to_unit(max(0.0, float(forecast_today) - float(waste_adjust)), unit)

        if delivery_not_entered:
            shortfall = None
            shortfall_msg = "Delivery not entered yet"
        else:
            shortfall = round_display_qty(max(0.0, float(prep_qty) - float(usable_stock)), unit, step_half_kg=True)
            shortfall_msg = None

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
                "delivery_not_entered": delivery_not_entered,
                "shortfall_message": shortfall_msg,
                "reason": _prep_reason(
                    target_date=target_date,
                    forecast_today=float(forecast_today),
                    waste_adjust=float(waste_adjust),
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


def _prep_fingerprint(db, rid: int) -> str:
    cnt, max_upd = (
        db.query(func.count(DailyEntry.id), func.max(DailyEntry.updated_at))
        .filter(DailyEntry.restaurant_id == rid)
        .first()
    )
    item_cnt = (
        db.query(func.count(Item.id))
        .filter(Item.restaurant_id == rid, Item.is_active.is_(True))
        .scalar()
        or 0
    )
    return f"{cnt}:{item_cnt}:{max_upd.isoformat() if max_upd else 'none'}"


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

    cache_key = f"prep:{rid}:{target_date.isoformat()}"
    fp = _prep_fingerprint(g.db, rid)
    cached = g.db.query(ExternalCache).filter(ExternalCache.key == cache_key).first()
    if cached:
        try:
            blob = json.loads(cached.payload_json)
            if blob.get("fp") == fp and isinstance(blob.get("payload"), dict):
                return jsonify(redact_costs(blob["payload"], g.current_user.role)), 200
        except Exception:
            pass

    payload = compute_prep_plan(g.db, g.restaurant, target_date)
    try:
        g.db.merge(
            ExternalCache(
                key=cache_key,
                payload_json=json.dumps({"fp": fp, "payload": payload}),
                fetched_at=datetime.now(timezone.utc),
            )
        )
        g.db.commit()
    except IntegrityError:
        g.db.rollback()
    return jsonify(redact_costs(payload, g.current_user.role)), 200
