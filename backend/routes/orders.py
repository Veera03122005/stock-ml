"""Order suggestion routes (Owner with costs, Manager redacted)."""

from datetime import date, datetime, timedelta, timezone
import json
import math
from zoneinfo import ZoneInfo

from flask import Blueprint, g, jsonify, request

from backend.auth.access import (
    error_response,
    redact_costs,
    require_restaurant_access,
    require_role,
)
from backend.models import OrderSuggestion
from backend.routes.predictions import compute_restaurant_predictions

orders_bp = Blueprint("orders", __name__)


def _today_in_tz(tz_name: str) -> date:
    try:
        return datetime.now(ZoneInfo(tz_name)).date()
    except Exception:
        return datetime.now(timezone.utc).date()


def _round_up_unit(value: float, unit: str) -> float:
    if value <= 0:
        return 0.0
    step = 0.5 if unit == "kg" else 1.0
    return round(math.ceil(value / step) * step, 2)


def compute_restaurant_orders(db, restaurant, for_date: date) -> dict:
    """Compute order suggestions via Agent A's module if present, else Section 4.3 formula."""
    try:
        from backend.ml.orders import generate_orders_for_restaurant  # type: ignore

        return generate_orders_for_restaurant(db=db, restaurant=restaurant, for_date=for_date)
    except ImportError:
        pass

    pred_data = compute_restaurant_predictions(db, restaurant, for_date)
    orders = []
    total_order_value = 0.0
    weekday_label = for_date.strftime("%A")

    for p in pred_data["predictions"]:
        cover_days = int(p.get("delivery_gap_days", 1))
        unit = p["unit"]
        shelf = int(p["shelf_life_days"])
        pred_cons = p["predicted_consumption"] or 0.0
        pred_waste = p["predicted_waste"] or 0.0
        sigma = float(p.get("_sigma", 0.0))
        latest_closing = float(p.get("_latest_closing", 0.0))

        need = round(cover_days * (pred_cons + pred_waste), 2)
        z = 0.84 if shelf <= 2 else 1.28
        safety = round(z * sigma * math.sqrt(cover_days), 2)
        usable_stock = 0.0 if shelf <= 1 else round(latest_closing, 2)
        raw_qty = max(0.0, need + safety - usable_stock)
        order_qty = _round_up_unit(raw_qty, unit) if p["model"] != "none" else 0.0

        if p["model"] == "none":
            reasons = ["Not enough data yet"]
        else:
            reasons = [
                f"Covers {cover_days} day{'s' if cover_days != 1 else ''}",
                f"{weekday_label} baseline",
                f"{safety} {unit} buffer",
                f"{usable_stock} usable leftover",
            ]

        reason_str = " · ".join(reasons)
        cost_per_unit = float(p.get("cost_per_unit", 0.0))
        order_value = round(order_qty * cost_per_unit, 2)
        total_order_value = round(total_order_value + order_value, 2)

        db.add(
            OrderSuggestion(
                restaurant_id=restaurant.id,
                item_id=p["item_id"],
                for_date=for_date,
                order_qty=order_qty,
                cover_days=cover_days,
                reason_json=json.dumps(reasons),
            )
        )

        orders.append(
            {
                "item_id": p["item_id"],
                "item_name": p["item_name"],
                "unit": unit,
                "order_qty": order_qty,
                "cover_days": cover_days,
                "need": need,
                "safety": safety,
                "usable_stock": usable_stock,
                "reason": reason_str,
                "reasons": reasons,
                "cost_per_unit": cost_per_unit,
                "order_value": order_value,
            }
        )

    db.commit()
    return {
        "restaurant_id": restaurant.id,
        "for_date": for_date.isoformat(),
        "has_pending_today": pred_data["has_pending_today"],
        "total_order_value": total_order_value,
        "orders": orders,
    }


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
