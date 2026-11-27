"""Order suggestion routes (Owner with costs, Manager redacted) wired to backend.ml.orders."""

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from flask import Blueprint, g, jsonify, request

from backend.auth.access import (
    error_response,
    redact_costs,
    require_restaurant_access,
    require_role,
)
from backend.ml.orders import generate_orders_for_restaurant

orders_bp = Blueprint("orders", __name__)


def _today_in_tz(tz_name: str) -> date:
    try:
        return datetime.now(ZoneInfo(tz_name)).date()
    except Exception:
        return datetime.now(timezone.utc).date()


def compute_restaurant_orders(db, restaurant, for_date: date) -> dict:
    """Single source of truth: delegate directly to backend.ml.orders."""
    return generate_orders_for_restaurant(db=db, restaurant=restaurant, for_date=for_date)


@orders_bp.get("/api/restaurants/<int:rid>/orders")
@require_role("owner", "manager")
@require_restaurant_access("rid")
def get_orders(rid: int):
    date_str = request.args.get("date")
    if date_str:
        try:
            for_date = date.fromisoformat(date_str.strip())
        except ValueError:
            return error_response("VALIDATION_ERROR", "Invalid 'date' (YYYY-MM-DD).", 400)
    else:
        for_date = _today_in_tz(g.restaurant.timezone) + timedelta(days=1)

    payload = compute_restaurant_orders(g.db, g.restaurant, for_date)
    return jsonify(redact_costs(payload, g.current_user.role)), 200
