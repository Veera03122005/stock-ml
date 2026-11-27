"""Predictions route (Owner, Manager only) with Agent A hook and history-rule fallback."""

from datetime import date, datetime, timedelta, timezone
from statistics import pstdev
from zoneinfo import ZoneInfo

from flask import Blueprint, g, jsonify, request

from backend.auth.access import error_response, require_restaurant_access, require_role
from backend.models import DailyEntry, Item, Prediction

predictions_bp = Blueprint("predictions", __name__)


def _today_in_tz(tz_name: str) -> date:
    try:
        return datetime.now(ZoneInfo(tz_name)).date()
    except Exception:
        return datetime.now(timezone.utc).date()


def compute_restaurant_predictions(db, restaurant, target_date: date) -> dict:
    """Compute per-item predictions using Agent A's ML module when present, else history-rule fallback."""
    try:
        from backend.ml.forecast import predict_for_restaurant  # type: ignore

        return predict_for_restaurant(db=db, restaurant=restaurant, target_date=target_date)
    except ImportError:
        pass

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

    items = (
        db.query(Item)
        .filter(Item.restaurant_id == restaurant.id, Item.is_active.is_(True))
        .order_by(Item.id.asc())
        .all()
    )

    results = []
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

        if approved_days < 7:
            model_name = "none"
            pred_cons = None
            pred_waste = None
            prep_less_qty = None
            prep_less_text = None
            message = "Not enough data yet"
        else:
            model_name = "ma7"
            tail = usable_rows[-7:]
            pred_cons = round(sum(r.consumption for r in tail) / len(tail), 2)
            pred_waste = round(sum(r.wasted for r in tail) / len(tail), 2)
            prep_less_qty = round(min(pred_waste, 0.30 * pred_cons), 2)
            prep_less_text = f"Prep about {prep_less_qty} {item.unit} less {item.name} tomorrow"
            message = None

        for kind, val in (("consumption", pred_cons), ("waste", pred_waste)):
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
                existing.value = val
                existing.model = model_name
            else:
                db.add(
                    Prediction(
                        restaurant_id=restaurant.id,
                        item_id=item.id,
                        target_date=target_date,
                        kind=kind,
                        value=val,
                        model=model_name,
                    )
                )

        # Compute sigma for order engine reuse
        tail_vals = [r.consumption for r in usable_rows[-14:]]
        sigma = round(pstdev(tail_vals), 3) if len(tail_vals) >= 2 else 0.0
        latest_closing = usable_rows[-1].closing if usable_rows else 0.0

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

    db.commit()

    return {
        "restaurant_id": restaurant.id,
        "target_date": target_date.isoformat(),
        "has_pending_today": has_pending_today,
        "weather": {
            "temp_max": None,
            "precipitation": None,
            "heavy_rain": False,
        },
        "holiday": {
            "is_holiday": False,
            "name": None,
            "type": "none",
            "verified": True,
            "days_to_next_holiday": None,
        },
        "predictions": results,
    }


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

    payload = compute_restaurant_predictions(g.db, g.restaurant, target_date)
    # Strip internal/cost fields from predictions response per contract
    cleaned_preds = []
    for p in payload["predictions"]:
        cleaned_preds.append(
            {
                "item_id": p["item_id"],
                "item_name": p["item_name"],
                "unit": p["unit"],
                "shelf_life_days": p["shelf_life_days"],
                "approved_days": p["approved_days"],
                "model": p["model"],
                "predicted_consumption": p["predicted_consumption"],
                "predicted_waste": p["predicted_waste"],
                "prep_less_qty": p["prep_less_qty"],
                "prep_less_text": p["prep_less_text"],
                "message": p["message"],
            }
        )
    payload["predictions"] = cleaned_preds
    return jsonify(payload), 200
