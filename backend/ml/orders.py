"""Order suggestion engine implementing PLAN.md Section 4.3."""

from datetime import date, timedelta
import json
import math
from pathlib import Path
from statistics import median

from backend.config import Config
from backend.ml.forecast import predict_for_restaurant
from backend.ml.units import format_qty, round_display_qty
from backend.models import DailyEntry, Insight, Item, OrderSuggestion, Restaurant
from backend.seed.demo import DEMO_ITEMS


def _shelf_bucket_key(shelf_life_days: int) -> str:
    sl = int(shelf_life_days)
    if sl <= 1:
        return "le_1"
    if sl <= 7:
        return "2_to_7"
    return "gt_7"


def compute_shelf_bucket_z(per_item_z: dict[str, float], items_meta: list | None = None) -> dict[str, float]:
    """Compute median learned z for shelf_life_days <= 1, 2-7, and > 7 from policy items."""
    shelf_by_name = {spec.name.strip().lower(): int(spec.shelf_life_days) for spec in (items_meta or DEMO_ITEMS)}
    buckets: dict[str, list[float]] = {"le_1": [], "2_to_7": [], "gt_7": []}
    for name, z_val in per_item_z.items():
        sl = shelf_by_name.get(name.strip().lower())
        if sl is not None:
            buckets[_shelf_bucket_key(sl)].append(float(z_val))
    all_vals = [float(v) for v in per_item_z.values()]
    global_med = round(float(median(all_vals)), 4) if all_vals else 0.5
    return {
        key: round(float(median(vals)), 4) if vals else global_med
        for key, vals in buckets.items()
    }


def load_order_z_policy(models_dir: Path | None = None) -> dict:
    """Load validation-selected per-item z and shelf-bucket medians from models_store."""
    policy_path = (models_dir or Config.MODELS_DIR) / "order_z_policy.json"
    if not policy_path.is_file():
        return {"per_item_z": {}, "shelf_bucket_z": {"le_1": 0.5, "2_to_7": 1.39, "gt_7": 1.28}}
    try:
        raw = json.loads(policy_path.read_text(encoding="utf-8"))
        per_item = {str(k).strip().lower(): float(v) for k, v in (raw.get("per_item_z") or {}).items()}
        bucket_raw = raw.get("shelf_bucket_z") or compute_shelf_bucket_z(per_item)
        shelf_bucket_z = {str(k): float(v) for k, v in bucket_raw.items()}
        return {"per_item_z": per_item, "shelf_bucket_z": shelf_bucket_z}
    except Exception:
        return {"per_item_z": {}, "shelf_bucket_z": {"le_1": 0.5, "2_to_7": 1.39, "gt_7": 1.28}}


def resolve_order_z(item_name: str, shelf_life_days: int, policy: dict | None = None) -> tuple[float, str]:
    """Resolve (z, z_source) from learned per-item policy or shelf-life bucket median."""
    pol = policy or load_order_z_policy()
    per_item = pol.get("per_item_z") or {}
    key = item_name.strip().lower()
    if key in per_item:
        return float(per_item[key]), "item"
    bucket_map = pol.get("shelf_bucket_z") or compute_shelf_bucket_z(per_item)
    b_key = _shelf_bucket_key(shelf_life_days)
    return float(bucket_map[b_key]), "shelf_bucket"


def round_up_unit(value: float, unit: str) -> float | int:
    """Round up to unit step: 0.5 for kg, 1 for L or pcs."""
    if value <= 0.0:
        return 0
    step = 0.5 if unit == "kg" else 1.0
    units = math.ceil(round(value / step, 9))
    res = round(units * step, 2)
    return int(round(res)) if abs(res - round(res)) < 1e-9 else round(res, 1)


def calculate_order_line(
    *,
    item_id: int,
    item_name: str,
    unit: str,
    shelf_life_days: int,
    delivery_gap_days: int,
    cost_per_unit: float,
    forecast_consumptions: list[float],
    predicted_wastes: list[float] | None = None,
    sigma_forecast: float,
    latest_closing: float,
    expired_stock: float = 0.0,
    model: str = "xgb_pooled",
    context_tags: list[str] | None = None,
    z_override: float | None = None,
    z_source: str | None = None,
    stock_pending_approval: bool = False,
) -> dict:
    """Calculate one item's order suggestion (consumption need + safety buffer - usable stock)."""
    cover_days = max(1, int(delivery_gap_days))

    if model == "none" or not forecast_consumptions:
        reasons = ["Not enough data yet"]
        return {
            "item_id": item_id,
            "item_name": item_name,
            "unit": unit,
            "order_qty": 0,
            "cover_days": cover_days,
            "need": 0,
            "safety": 0,
            "usable_stock": 0,
            "reason": " · ".join(reasons),
            "reasons": reasons,
            "cost_per_unit": round(float(cost_per_unit), 2),
            "order_value": 0.0,
            "z_source": z_source or "shelf_bucket",
            "pending_approval": False,
        }

    cons_horizon = [float(x) for x in forecast_consumptions[:cover_days]]
    if len(cons_horizon) < cover_days and cons_horizon:
        cons_horizon.extend([cons_horizon[-1]] * (cover_days - len(cons_horizon)))

    # Predicted waste informs prep reduction, NOT order quantities.
    need = round(sum(cons_horizon), 2)
    z = float(z_override) if z_override is not None else (0.84 if int(shelf_life_days) <= 2 else 1.28)
    resolved_z_source = z_source or ("item" if z_override is not None else "shelf_bucket")
    safety = round(z * float(sigma_forecast) * math.sqrt(cover_days), 2)

    if int(shelf_life_days) <= 1:
        usable_stock = 0.0
    else:
        usable_stock = round(max(0.0, float(latest_closing) - max(0.0, float(expired_stock))), 2)

    raw_order = max(0.0, need + safety - usable_stock)
    order_qty = round_up_unit(raw_order, unit)
    order_value = round(float(order_qty) * float(cost_per_unit), 2)

    reasons = [f"Covers {cover_days} day{'s' if cover_days != 1 else ''}"]
    if context_tags:
        reasons.extend(context_tags)
    reasons.append(f"{format_qty(safety, unit)} {unit} buffer")
    reasons.append(f"{format_qty(usable_stock, unit)} usable leftover")
    if stock_pending_approval:
        reasons.append("pending approval")

    return {
        "item_id": item_id,
        "item_name": item_name,
        "unit": unit,
        "order_qty": order_qty,
        "cover_days": cover_days,
        "need": need,
        "safety": safety,
        "usable_stock": usable_stock,
        "reason": " · ".join(reasons),
        "reasons": reasons,
        "cost_per_unit": round(float(cost_per_unit), 2),
        "order_value": order_value,
        "z_source": resolved_z_source,
        "pending_approval": bool(stock_pending_approval),
    }


def _compute_expired_portion(db, restaurant_id: int, item: Item, for_date: date, latest_closing: float) -> float:
    """Estimate portion of latest_closing older than item.shelf_life_days."""
    if item.shelf_life_days <= 1:
        return latest_closing
    if latest_closing <= 0:
        return 0.0
    window_start = for_date - timedelta(days=item.shelf_life_days)
    recent_delivered = sum(
        float(r[0])
        for r in db.query(DailyEntry.delivered)
        .filter(
            DailyEntry.restaurant_id == restaurant_id,
            DailyEntry.item_id == item.id,
            DailyEntry.entry_date >= window_start,
            DailyEntry.entry_date < for_date,
        )
        .all()
    )
    if recent_delivered <= 0:
        return 0.0
    return max(0.0, latest_closing - recent_delivered)


def generate_orders_for_restaurant(
    db,
    restaurant: Restaurant,
    for_date: date,
    models_dir: Path | None = None,
) -> dict:
    """Compute and persist order suggestions for all active items in `restaurant`."""
    z_policy = load_order_z_policy(models_dir)
    day0_preds = predict_for_restaurant(db, restaurant, for_date, models_dir=models_dir, persist=True)
    items_by_id = {
        it.id: it
        for it in db.query(Item)
        .filter(Item.restaurant_id == restaurant.id, Item.is_active.is_(True))
        .all()
    }

    max_gap = max((it.delivery_gap_days for it in items_by_id.values()), default=1)
    horizon_cache: dict[int, dict] = {0: day0_preds}
    for offset in range(1, max_gap):
        horizon_cache[offset] = predict_for_restaurant(
            db, restaurant, for_date + timedelta(days=offset), models_dir=models_dir, persist=False
        )

    day_label = for_date.strftime("%A")
    tags = [f"{day_label} baseline"]
    hol = day0_preds.get("holiday") or {}
    if hol.get("is_holiday") and hol.get("name"):
        tags = [f"{day_label} + {hol['name']}"]
    weather = day0_preds.get("weather") or {}
    if weather.get("heavy_rain"):
        tags.append("heavy rain adjustment")

    orders: list[dict] = []
    total_order_value = 0.0
    orders_changed = False

    for p in day0_preds["predictions"]:
        iid = p["item_id"]
        item = items_by_id.get(iid)
        if not item:
            continue

        cover_days = max(1, int(item.delivery_gap_days))
        cons_list: list[float] = []
        waste_list: list[float] = []
        if p["model"] != "none":
            for offset in range(cover_days):
                h_day = horizon_cache[offset]
                match = next((x for x in h_day["predictions"] if x["item_id"] == iid), None)
                if match and match["predicted_consumption"] is not None:
                    cons_list.append(float(match["predicted_consumption"]))
                    waste_list.append(float(match["predicted_waste"] or 0.0))

        latest_entry = (
            db.query(DailyEntry)
            .filter(
                DailyEntry.restaurant_id == restaurant.id,
                DailyEntry.item_id == item.id,
                DailyEntry.entry_date < for_date,
            )
            .order_by(DailyEntry.entry_date.desc())
            .first()
        )
        latest_closing = float(latest_entry.closing) if latest_entry else 0.0
        stock_pending_approval = bool(
            latest_entry and latest_entry.status == "submitted" and item.shelf_life_days > 1
        )
        expired = _compute_expired_portion(db, restaurant.id, item, for_date, latest_closing)
        z_val, z_src = resolve_order_z(item.name, item.shelf_life_days, z_policy)

        line = calculate_order_line(
            item_id=item.id,
            item_name=item.name,
            unit=item.unit,
            shelf_life_days=item.shelf_life_days,
            delivery_gap_days=item.delivery_gap_days,
            cost_per_unit=item.cost_per_unit,
            forecast_consumptions=cons_list,
            predicted_wastes=waste_list,
            sigma_forecast=float(p.get("_sigma", 0.0)),
            latest_closing=latest_closing,
            expired_stock=expired,
            model=p["model"],
            context_tags=tags,
            z_override=z_val,
            z_source=z_src,
            stock_pending_approval=stock_pending_approval,
        )
        total_order_value = round(total_order_value + line["order_value"], 2)

        existing = (
            db.query(OrderSuggestion)
            .filter(
                OrderSuggestion.restaurant_id == restaurant.id,
                OrderSuggestion.item_id == item.id,
                OrderSuggestion.for_date == for_date,
            )
            .first()
        )
        if existing:
            if float(existing.order_qty) != float(line["order_qty"]):
                orders_changed = True
            existing.order_qty = line["order_qty"]
            existing.cover_days = line["cover_days"]
            existing.reason_json = json.dumps(line["reasons"])
        else:
            orders_changed = True
            db.add(
                OrderSuggestion(
                    restaurant_id=restaurant.id,
                    item_id=item.id,
                    for_date=for_date,
                    order_qty=line["order_qty"],
                    cover_days=line["cover_days"],
                    reason_json=json.dumps(line["reasons"]),
                )
            )
        orders.append(line)

    if orders_changed:
        db.query(Insight).filter(
            Insight.restaurant_id == restaurant.id,
            Insight.for_date == for_date,
        ).delete(synchronize_session=False)
    db.commit()
    return {
        "restaurant_id": restaurant.id,
        "for_date": for_date.isoformat(),
        "has_pending_today": day0_preds["has_pending_today"],
        "total_order_value": total_order_value,
        "orders": orders,
    }
