"""Insights route (Owner, Manager only; cached per restaurant and date, no costs)."""

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from flask import Blueprint, g, jsonify, request

from backend.auth.access import error_response, require_restaurant_access, require_role
from backend.llm.gemini import ADVICE_LABEL, TEMPLATE_ADVICE_LABEL, build_advice_payload, generate_advice
from backend.models import Insight
from backend.routes.orders import compute_restaurant_orders, format_orders_payload
from backend.routes.predictions import compute_restaurant_predictions, format_predictions_payload

insights_bp = Blueprint("insights", __name__)


def _today_in_tz(tz_name: str) -> date:
    try:
        return datetime.now(ZoneInfo(tz_name)).date()
    except Exception:
        return datetime.now(timezone.utc).date()


def _bullets_from_text(text: str) -> list[str]:
    return [
        ln.lstrip("-*• ").strip()
        for ln in text.splitlines()
        if ln.strip()
    ]


@insights_bp.get("/api/restaurants/<int:rid>/insights")
@require_role("owner", "manager")
@require_restaurant_access("rid")
def get_insights(rid: int):
    date_str = request.args.get("date")
    if date_str:
        try:
            for_date = date.fromisoformat(date_str.strip())
        except ValueError:
            return error_response("VALIDATION_ERROR", "Invalid 'date' (YYYY-MM-DD).", 400)
    else:
        for_date = _today_in_tz(g.restaurant.timezone) + timedelta(days=1)

    cached = (
        g.db.query(Insight)
        .filter(Insight.restaurant_id == rid, Insight.for_date == for_date)
        .order_by(Insight.id.desc())
        .first()
    )
    if cached:
        cached_label = TEMPLATE_ADVICE_LABEL if cached.source == "template" else ADVICE_LABEL
        return (
            jsonify(
                {
                    "restaurant_id": rid,
                    "for_date": for_date.isoformat(),
                    "label": cached_label,
                    "source": cached.source,
                    "text": cached.text,
                    "bullets": _bullets_from_text(cached.text),
                }
            ),
            200,
        )

    preds_data = format_predictions_payload(compute_restaurant_predictions(g.db, g.restaurant, for_date))
    preds = preds_data.get("predictions") or []
    all_not_enough = (len(preds) == 0) or all(
        p.get("model") == "none" or p.get("predicted_consumption") is None
        for p in preds
    )

    if all_not_enough:
        days_so_far = min(7, max((int(p.get("approved_days") or 0) for p in preds), default=0))
        warmup_msg = (
            f"Not enough history yet: SmartStock needs 7 days of approved entries ({days_so_far} of 7)"
        )
        advice = {
            "source": "template",
            "text": f"- {warmup_msg}",
            "bullets": [warmup_msg],
            "label": TEMPLATE_ADVICE_LABEL,
        }
    else:
        orders_data = format_orders_payload(compute_restaurant_orders(g.db, g.restaurant, for_date))
        context = build_advice_payload(for_date.isoformat(), preds_data, orders_data)
        advice = generate_advice(context)

    row = Insight(
        restaurant_id=rid,
        for_date=for_date,
        text=advice["text"],
        source=advice["source"],
    )
    g.db.add(row)
    g.db.commit()

    return (
        jsonify(
            {
                "restaurant_id": rid,
                "for_date": for_date.isoformat(),
                "label": advice["label"],
                "source": advice["source"],
                "text": advice["text"],
                "bullets": advice["bullets"],
            }
        ),
        200,
    )
