"""Predictions route (Owner, Manager only) wired directly to backend.ml.forecast."""

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from flask import Blueprint, g, jsonify, request

from backend.auth.access import error_response, require_restaurant_access, require_role
from backend.ml.forecast import predict_for_restaurant
from backend.ml.units import format_qty, round_display_qty

predictions_bp = Blueprint("predictions", __name__)


def _today_in_tz(tz_name: str) -> date:
    try:
        return datetime.now(ZoneInfo(tz_name)).date()
    except Exception:
        return datetime.now(timezone.utc).date()


def compute_restaurant_predictions(db, restaurant, target_date: date) -> dict:
    """Single source of truth: delegate directly to backend.ml.forecast."""
    return predict_for_restaurant(db=db, restaurant=restaurant, target_date=target_date)


def format_predictions_payload(payload: dict) -> dict:
    """Apply unit-aware display rounding and strip internal fields for API & advice."""
    cleaned_preds = []
    for p in payload.get("predictions", []):
        unit = str(p.get("unit") or "kg")
        pc = round_display_qty(p.get("predicted_consumption"), unit)
        pw = round_display_qty(p.get("predicted_waste"), unit)
        plq = round_display_qty(p.get("prep_less_qty"), unit, step_half_kg=True)
        plt = (
            f"Prep about {format_qty(plq, unit, step_half_kg=True)} {unit} less {p['item_name']} tomorrow"
            if plq is not None
            else p.get("prep_less_text")
        )
        cleaned_preds.append(
            {
                "item_id": p["item_id"],
                "item_name": p["item_name"],
                "unit": unit,
                "shelf_life_days": p["shelf_life_days"],
                "approved_days": p["approved_days"],
                "model": p["model"],
                "predicted_consumption": pc,
                "predicted_waste": pw,
                "prep_less_qty": plq,
                "prep_less_text": plt,
                "message": p["message"],
            }
        )
    out = dict(payload)
    out["predictions"] = cleaned_preds
    return out


@predictions_bp.get("/api/restaurants/<int:rid>/predictions")
@require_role("owner", "manager")
@require_restaurant_access("rid")
def get_predictions(rid: int):
    date_str = request.args.get("date")
    if date_str:
        try:
            target_date = date.fromisoformat(date_str.strip())
        except ValueError:
            return error_response("VALIDATION_ERROR", "Invalid 'date' (YYYY-MM-DD).", 400)
    else:
        target_date = _today_in_tz(g.restaurant.timezone) + timedelta(days=1)

    payload = format_predictions_payload(compute_restaurant_predictions(g.db, g.restaurant, target_date))
    return jsonify(payload), 200
