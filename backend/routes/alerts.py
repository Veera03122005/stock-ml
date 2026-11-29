"""Operational alerts routes and rule evaluator (Addendum F3)."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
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
from backend.config import get_device_offline_minutes
from backend.ml.forecast import predict_for_restaurant
from backend.ml.units import format_qty
from backend.models import (
    AlertDismissal,
    AuditLog,
    DailyEntry,
    Device,
    ExternalCache,
    Insight,
    Item,
    Prediction,
    ScaleReading,
)

alerts_bp = Blueprint("alerts", __name__)

SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}


def _shortfall_severity(shortfall: float, demand: float) -> str | None:
    """Map shortfall gap percentage to severity (<3% ignore, 3-10% medium, >10% high)."""
    if demand <= 0 or shortfall <= 0:
        return None
    gap_pct = shortfall / demand
    if gap_pct < 0.03:
        return None
    if gap_pct <= 0.10:
        return "medium"
    return "high"


def _dt_to_local_date(dt_val: datetime | None, tz_name: str, fallback: date) -> date:
    if dt_val is None:
        return fallback
    aware = dt_val if dt_val.tzinfo else dt_val.replace(tzinfo=timezone.utc)
    try:
        return aware.astimezone(ZoneInfo(tz_name)).date()
    except Exception:
        return aware.date()


def invalidate_operational_caches(db, restaurant_id: int) -> None:
    """Clear cached alerts, prep plan, and insights for a restaurant."""
    db.query(ExternalCache).filter(
        (ExternalCache.key.like(f"alerts:{restaurant_id}:%"))
        | (ExternalCache.key.like(f"prep:{restaurant_id}:%"))
    ).delete(synchronize_session=False)
    db.query(Insight).filter(Insight.restaurant_id == restaurant_id).delete(
        synchronize_session=False
    )


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _today_in_tz(tz_name: str) -> date:
    try:
        return _now_utc().astimezone(ZoneInfo(tz_name)).date()
    except Exception:
        return _now_utc().date()


def _db_fingerprint(db, rid: int) -> str:
    entry_count, max_upd = (
        db.query(func.count(DailyEntry.id), func.max(DailyEntry.updated_at))
        .filter(DailyEntry.restaurant_id == rid)
        .first()
    )
    item_count = (
        db.query(func.count(Item.id))
        .filter(Item.restaurant_id == rid, Item.is_active.is_(True))
        .scalar()
        or 0
    )
    pred_count = (
        db.query(func.count(Prediction.id))
        .filter(Prediction.restaurant_id == rid)
        .scalar()
        or 0
    )
    dev_count, max_seen = (
        db.query(func.count(Device.id), func.max(Device.last_seen_at))
        .filter(Device.restaurant_id == rid)
        .first()
    )
    sr_count, max_sr = (
        db.query(func.count(ScaleReading.id), func.max(ScaleReading.received_at))
        .filter(ScaleReading.restaurant_id == rid)
        .first()
    )
    upd_s = max_upd.isoformat() if max_upd else "none"
    seen_s = max_seen.isoformat() if max_seen else "none"
    sr_s = max_sr.isoformat() if max_sr else "none"
    return f"{entry_count}:{item_count}:{pred_count}:{upd_s}:{dev_count}:{seen_s}:{sr_count}:{sr_s}"


def _evaluate_alerts(db, restaurant, target_date: date) -> list[dict]:
    rid = restaurant.id
    items = (
        db.query(Item)
        .filter(Item.restaurant_id == rid, Item.is_active.is_(True))
        .order_by(Item.id.asc())
        .all()
    )
    if not items:
        return []

    yesterday = target_date - timedelta(days=1)
    lookback_start = target_date - timedelta(days=15)
    entries = (
        db.query(DailyEntry)
        .filter(
            DailyEntry.restaurant_id == rid,
            DailyEntry.entry_date >= lookback_start,
            DailyEntry.entry_date <= target_date,
        )
        .all()
    )
    by_item_date: dict[tuple[int, date], DailyEntry] = {
        (e.item_id, e.entry_date): e for e in entries
    }

    forecast_payload = predict_for_restaurant(db=db, restaurant=restaurant, target_date=target_date, persist=False)
    preds_by_item = {int(p["item_id"]): p for p in forecast_payload.get("predictions", [])}
    fc_by_date_item: dict[date, dict[int, float | None]] = {
        target_date: {
            int(p["item_id"]): (float(p["predicted_consumption"]) if p.get("predicted_consumption") is not None else None)
            for p in forecast_payload.get("predictions", [])
        }
    }

    last_prior_deliv_map = {
        item_id: max_dt
        for item_id, max_dt in db.query(DailyEntry.item_id, func.max(DailyEntry.entry_date))
        .filter(
            DailyEntry.restaurant_id == rid,
            DailyEntry.entry_date < target_date,
            DailyEntry.delivered > 0,
        )
        .group_by(DailyEntry.item_id)
        .all()
    }

    def _forecast_for_day(d: date, item_id: int, fallback_fc: float) -> float:
        if d not in fc_by_date_item:
            pl = predict_for_restaurant(db=db, restaurant=restaurant, target_date=d, persist=False)
            fc_by_date_item[d] = {
                int(p["item_id"]): (float(p["predicted_consumption"]) if p.get("predicted_consumption") is not None else None)
                for p in pl.get("predictions", [])
            }
        val = fc_by_date_item[d].get(item_id)
        return float(val) if val is not None else fallback_fc

    alerts: list[dict] = []
    missing_yesterday_names: list[str] = []
    delivery_not_entered_items: list[str] = []

    earliest_entry_by_item = {
        item_id: min_dt
        for item_id, min_dt in db.query(DailyEntry.item_id, func.min(DailyEntry.entry_date))
        .filter(DailyEntry.restaurant_id == rid)
        .group_by(DailyEntry.item_id)
        .all()
        if min_dt is not None
    }
    item_created_at_map = {
        int(log.entity_id): _dt_to_local_date(log.at, restaurant.timezone, target_date)
        for log in db.query(AuditLog)
        .filter(
            AuditLog.restaurant_id == rid,
            AuditLog.entity == "items",
            AuditLog.action == "item_created",
            AuditLog.entity_id.isnot(None),
        )
        .all()
    }
    rest_created_date = _dt_to_local_date(getattr(restaurant, "created_at", None), restaurant.timezone, target_date)
    rest_earliest_entry = min(earliest_entry_by_item.values()) if earliest_entry_by_item else None
    rest_effective_start = min(rest_created_date, rest_earliest_entry) if rest_earliest_entry else rest_created_date

    for it in items:
        y_entry = by_item_date.get((it.id, yesterday))
        t_entry = by_item_date.get((it.id, target_date))

        item_created_date = item_created_at_map.get(it.id, rest_created_date)
        item_earliest_entry = earliest_entry_by_item.get(it.id)
        item_effective_start = (
            min(item_created_date, item_earliest_entry) if item_earliest_entry else item_created_date
        )
        if y_entry is None and yesterday >= rest_effective_start and yesterday >= item_effective_start:
            missing_yesterday_names.append(it.name)

        prev_closing = 0.0 if it.shelf_life_days <= 1 else (float(y_entry.closing) if y_entry else 0.0)
        today_delivered = float(t_entry.delivered) if t_entry else 0.0
        usable_stock = round(max(0.0, prev_closing + today_delivered), 2)

        gap = max(1, int(it.delivery_gap_days))
        last_prior_deliv = last_prior_deliv_map.get(it.id)
        delivery_due_today = True if gap <= 1 else (
            last_prior_deliv is None or (target_date - last_prior_deliv).days >= gap
        )
        has_today_delivered = t_entry is not None and t_entry.delivered is not None

        # Rule 6: opening_mismatch (>5% difference between today's opening and yesterday's closing)
        if t_entry is not None and y_entry is not None and float(y_entry.closing) > 0:
            y_close = float(y_entry.closing)
            t_open = float(t_entry.opening)
            if abs(t_open - y_close) / y_close > 0.05:
                pct = round(abs(t_open - y_close) / y_close * 100, 1)
                alerts.append(
                    {
                        "key": f"opening_mismatch:{it.id}",
                        "type": "opening_mismatch",
                        "severity": "low",
                        "item_id": it.id,
                        "title": f"Opening mismatch for {it.name}",
                        "detail": (
                            f"Today's opening ({format_qty(t_open, it.unit)} {it.unit}) differs from "
                            f"yesterday's closing ({format_qty(y_close, it.unit)} {it.unit}) by {pct}%."
                        ),
                        "action_hint": "Verify today's opening stock",
                        "target_route": "/entry",
                    }
                )

        # Forecast-based rules: stockout_risk / delivery_not_entered & shortfall_after_delivery
        pred = preds_by_item.get(it.id) or {}
        raw_fc = pred.get("predicted_consumption")
        if raw_fc is not None and float(raw_fc) > 0:
            fc_today = float(raw_fc)
            if delivery_due_today and not has_today_delivered:
                delivery_not_entered_items.append(it.name)
            elif usable_stock < 0.60 * fc_today:
                shortfall = max(0.0, fc_today - usable_stock)
                sev = _shortfall_severity(shortfall, fc_today)
                if sev is not None:
                    alerts.append(
                        {
                            "key": f"stockout_risk:{it.id}",
                            "type": "stockout_risk",
                            "severity": sev,
                            "item_id": it.id,
                            "title": f"Low usable stock for {it.name}",
                            "detail": (
                                f"Usable stock ({format_qty(usable_stock, it.unit)} {it.unit}) is below 60% "
                                f"of today's forecast ({format_qty(fc_today, it.unit)} {it.unit})."
                            ),
                            "action_hint": "Order or move stock now",
                            "target_route": "/orders",
                            "cost_impact": round(shortfall * float(it.cost_per_unit), 2),
                        }
                    )

            if gap > 1:
                effective_last_deliv = (
                    target_date if (t_entry is not None and float(t_entry.delivered) > 0) else last_prior_deliv
                )
                next_delivery_date = (
                    effective_last_deliv + timedelta(days=gap) if effective_last_deliv else target_date
                )
                days_until_next = (next_delivery_date - target_date).days
                # Evaluate only when next delivery is > 1 day away; if due today without entry, don't assume zero delivery
                if days_until_next > 1:
                    gap_forecast = round(
                        sum(_forecast_for_day(target_date + timedelta(days=k), it.id, fc_today) for k in range(days_until_next)),
                        2,
                    )
                    if usable_stock < gap_forecast:
                        gap_shortfall = max(0.0, gap_forecast - usable_stock)
                        gap_sev = _shortfall_severity(gap_shortfall, gap_forecast)
                        if gap_sev is not None:
                            alerts.append(
                                {
                                    "key": f"shortfall_after_delivery:{it.id}",
                                    "type": "shortfall_after_delivery",
                                    "severity": gap_sev,
                                    "item_id": it.id,
                                    "title": f"Delivery gap shortfall for {it.name}",
                                    "detail": (
                                        f"Next delivery is scheduled for {next_delivery_date.isoformat()} "
                                        f"({days_until_next} day{'s' if days_until_next != 1 else ''} away); "
                                        f"current stock + delivery ({format_qty(usable_stock, it.unit)} {it.unit}) is below "
                                        f"forecast ({format_qty(gap_forecast, it.unit)} {it.unit})."
                                    ),
                                    "action_hint": "Review order cover days",
                                    "target_route": "/orders",
                                    "cost_impact": round(gap_shortfall * float(it.cost_per_unit), 2),
                                }
                            )

        # Rule 3: waste_trend (last 7 days vs prior 7 days >= +30% ratio)
        recent_end = target_date if t_entry is not None else yesterday
        recent_rows = [
            by_item_date[(it.id, recent_end - timedelta(days=d))]
            for d in range(7)
            if (it.id, recent_end - timedelta(days=d)) in by_item_date
        ]
        prior_rows = [
            by_item_date[(it.id, recent_end - timedelta(days=7 + d))]
            for d in range(7)
            if (it.id, recent_end - timedelta(days=7 + d)) in by_item_date
        ]
        if len(recent_rows) >= 7 and len(prior_rows) >= 1:
            rec_cons = sum(float(r.consumption) for r in recent_rows)
            rec_waste = sum(float(r.wasted) for r in recent_rows)
            pri_cons = sum(float(r.consumption) for r in prior_rows)
            pri_waste = sum(float(r.wasted) for r in prior_rows)
            rec_denom = rec_cons + rec_waste
            pri_denom = pri_cons + pri_waste
            if rec_denom > 0 and pri_denom > 0:
                rec_ratio = rec_waste / rec_denom
                pri_ratio = pri_waste / pri_denom
                if pri_ratio > 0 and rec_ratio >= 1.30 * pri_ratio:
                    pct_inc = round(((rec_ratio - pri_ratio) / pri_ratio) * 100)
                    alerts.append(
                        {
                            "key": f"waste_trend:{it.id}",
                            "type": "waste_trend",
                            "severity": "medium",
                            "item_id": it.id,
                            "title": f"Rising waste on {it.name}",
                            "detail": (
                                f"7-day waste ratio is {round(rec_ratio * 100, 1)}% vs {round(pri_ratio * 100, 1)}% "
                                f"the week before (+{pct_inc}%)."
                            ),
                            "action_hint": "Trim prep quantity",
                            "target_route": "/orders",
                            "cost_impact": round(rec_waste * float(it.cost_per_unit), 2),
                        }
                    )

    # Single low-severity notice when scheduled deliveries lack today's entry
    if delivery_not_entered_items:
        alerts.append(
            {
                "key": "delivery_not_entered",
                "type": "delivery_not_entered",
                "severity": "low",
                "item_id": None,
                "title": "Today's delivery not entered yet",
                "detail": f"Awaiting today's entry/delivery confirmation for: {', '.join(delivery_not_entered_items)}.",
                "action_hint": "Enter today's stock & deliveries",
                "target_route": "/entry",
            }
        )

    # Rule 4: missing_entry for yesterday
    if missing_yesterday_names:
        sample = ", ".join(missing_yesterday_names[:3])
        extra = f" (+{len(missing_yesterday_names) - 3} more)" if len(missing_yesterday_names) > 3 else ""
        alerts.append(
            {
                "key": "missing_entry",
                "type": "missing_entry",
                "severity": "medium",
                "item_id": None,
                "title": "Missing yesterday's stock entry",
                "detail": f"No entry recorded on {yesterday.isoformat()} for: {sample}{extra}.",
                "action_hint": "Complete daily entry",
                "target_route": "/entry",
            }
        )

    # Rule 5: pending_approvals older than 1 day
    cutoff_old = target_date - timedelta(days=1)
    stale_pending = (
        db.query(func.count(DailyEntry.id))
        .filter(
            DailyEntry.restaurant_id == rid,
            DailyEntry.status == "submitted",
            DailyEntry.entry_date < cutoff_old,
        )
        .scalar()
        or 0
    )
    if stale_pending > 0:
        alerts.append(
            {
                "key": "pending_approvals",
                "type": "pending_approvals",
                "severity": "medium",
                "item_id": None,
                "title": f"{stale_pending} old pending approvals",
                "detail": f"{stale_pending} submitted stock entries before {cutoff_old.isoformat()} are still waiting approval.",
                "action_hint": "Review and approve entries",
                "target_route": "/approvals",
            }
        )

    # Rule 7: forecast_drift (7-day restaurant WAPE > 15%)
    wape_days_start = target_date - timedelta(days=7)
    wape_entries = (
        db.query(DailyEntry)
        .filter(
            DailyEntry.restaurant_id == rid,
            DailyEntry.entry_date >= wape_days_start,
            DailyEntry.entry_date < target_date,
        )
        .all()
    )
    stored_preds = {
        (p.item_id, p.target_date): float(p.value)
        for p in db.query(Prediction)
        .filter(
            Prediction.restaurant_id == rid,
            Prediction.kind == "consumption",
            Prediction.target_date >= wape_days_start,
            Prediction.target_date < target_date,
            Prediction.value.isnot(None),
        )
        .all()
    }
    if wape_entries and stored_preds:
        abs_err = 0.0
        actual_sum = 0.0
        matched = 0
        for e in wape_entries:
            pv = stored_preds.get((e.item_id, e.entry_date))
            if pv is not None:
                abs_err += abs(pv - float(e.consumption))
                actual_sum += max(0.0, float(e.consumption))
                matched += 1
        if matched > 0 and actual_sum > 0:
            wape = abs_err / actual_sum
            if wape > 0.15:
                alerts.append(
                    {
                        "key": "forecast_drift",
                        "type": "forecast_drift",
                        "severity": "low",
                        "item_id": None,
                        "title": "Predictions less reliable this week",
                        "detail": f"7-day forecast-vs-actual WAPE is {round(wape * 100, 1)}% (> 15%).",
                        "action_hint": "Check recent entries & predictions",
                        "target_route": "/predictions",
                    }
                )

    if getattr(restaurant, "entry_mode", "manual") == "sensor":
        now_utc = _now_utc()
        try:
            now_local = now_utc.astimezone(ZoneInfo(restaurant.timezone))
        except Exception:
            now_local = now_utc

        # Sensor Rule 1: device_offline (> DEVICE_OFFLINE_MINUTES without heartbeat between 08:00 and 23:00 local)
        offline_mins = get_device_offline_minutes()
        offline_secs = offline_mins * 60
        if target_date == now_local.date() and time(8, 0) <= now_local.time() <= time(23, 0):
            active_devs = (
                db.query(Device)
                .filter(Device.restaurant_id == rid, Device.is_active.is_(True))
                .order_by(Device.id.asc())
                .all()
            )
            for dev in active_devs:
                seen = (
                    (dev.last_seen_at if dev.last_seen_at.tzinfo else dev.last_seen_at.replace(tzinfo=timezone.utc))
                    if dev.last_seen_at
                    else None
                )
                if seen is None or (now_utc - seen).total_seconds() > offline_secs:
                    alerts.append(
                        {
                            "key": f"device_offline:{dev.id}",
                            "type": "device_offline",
                            "severity": "medium",
                            "item_id": None,
                            "title": f"Scale offline: {dev.name} ({dev.device_code})",
                            "detail": f"No heartbeat received in over {offline_mins} minutes during kitchen hours (08:00–23:00).",
                            "action_hint": "Check scale power & Wi-Fi",
                            "target_route": "/devices",
                        }
                    )

        # Sensor Rule 2 & 3: scale_manual_mismatch & readings_not_used
        pending_readings = (
            db.query(ScaleReading)
            .filter(ScaleReading.restaurant_id == rid, ScaleReading.status == "pending")
            .order_by(ScaleReading.received_at.desc(), ScaleReading.id.desc())
            .all()
        )
        latest_pending_for_day: dict[tuple[int, str], ScaleReading] = {}
        stale_unused_count = 0
        items_by_id = {it.id: it for it in items}
        for sr in pending_readings:
            rec_aware = sr.received_at if sr.received_at.tzinfo else sr.received_at.replace(tzinfo=timezone.utc)
            if (now_utc - rec_aware) > timedelta(hours=6):
                stale_unused_count += 1
            if sr.entry_date == target_date and (sr.item_id, sr.field) not in latest_pending_for_day:
                latest_pending_for_day[(sr.item_id, sr.field)] = sr

        for (sr_item_id, field), sr in latest_pending_for_day.items():
            it_obj = items_by_id.get(sr_item_id)
            t_entry = by_item_date.get((sr_item_id, target_date))
            if not it_obj or not t_entry:
                continue
            src = getattr(t_entry, f"{field}_source", "manual")
            manual_val = float(getattr(t_entry, field))
            scale_kg = float(sr.weight_kg)
            if src == "manual" and scale_kg > 0 and abs(manual_val - scale_kg) / scale_kg > 0.05:
                alerts.append(
                    {
                        "key": f"scale_manual_mismatch:{it_obj.id}:{field}",
                        "type": "scale_manual_mismatch",
                        "severity": "low",
                        "item_id": it_obj.id,
                        "title": f"Scale vs manual mismatch on {it_obj.name}",
                        "detail": (
                            f"Manual {field} ({manual_val:.2f} kg) differs >5% from pending scale reading "
                            f"({scale_kg:.2f} kg) — check which is right."
                        ),
                        "action_hint": "Verify entry vs scale reading",
                        "target_route": "/entry",
                    }
                )

        if stale_unused_count > 0:
            alerts.append(
                {
                    "key": "readings_not_used",
                    "type": "readings_not_used",
                    "severity": "low",
                    "item_id": None,
                    "title": f"{stale_unused_count} unused scale reading{'s' if stale_unused_count != 1 else ''}",
                    "detail": f"{stale_unused_count} pending scale reading{'s are' if stale_unused_count != 1 else ' is'} older than 6 hours.",
                    "action_hint": "Review pending scale readings on Daily Entry",
                    "target_route": "/entry",
                }
            )

    alerts.sort(key=lambda a: (SEVERITY_ORDER.get(a["severity"], 9), a["key"]))
    return alerts


def get_or_compute_alerts(db, restaurant, target_date: date) -> list[dict]:
    cache_key = f"alerts:{restaurant.id}:{target_date.isoformat()}"
    fp = _db_fingerprint(db, restaurant.id)
    cached = db.query(ExternalCache).filter(ExternalCache.key == cache_key).first()
    if cached:
        try:
            blob = json.loads(cached.payload_json)
            if blob.get("fp") == fp and isinstance(blob.get("alerts"), list):
                return blob["alerts"]
        except Exception:
            pass

    computed = _evaluate_alerts(db, restaurant, target_date)
    payload_str = json.dumps({"fp": fp, "alerts": computed})
    try:
        db.merge(ExternalCache(key=cache_key, payload_json=payload_str, fetched_at=datetime.now(timezone.utc)))
        db.commit()
    except IntegrityError:
        db.rollback()
    return computed


@alerts_bp.get("/api/restaurants/<int:rid>/alerts")
@require_role("owner", "manager")
@require_restaurant_access("rid")
def list_alerts(rid: int):
    date_str = request.args.get("date")
    if date_str:
        try:
            target_date = date.fromisoformat(date_str.strip())
        except ValueError:
            return error_response("VALIDATION_ERROR", "Invalid 'date' (YYYY-MM-DD).", 400)
    else:
        target_date = _today_in_tz(g.restaurant.timezone)

    all_alerts = get_or_compute_alerts(g.db, g.restaurant, target_date)
    dismissed_keys = {
        row.alert_key
        for row in g.db.query(AlertDismissal)
        .filter(
            AlertDismissal.user_id == g.current_user.id,
            AlertDismissal.restaurant_id == rid,
            AlertDismissal.dismissed_for_date == target_date,
        )
        .all()
    }
    visible = [dict(a) for a in all_alerts if a["key"] not in dismissed_keys]
    payload = {
        "restaurant_id": rid,
        "date": target_date.isoformat(),
        "count": len(visible),
        "alerts": visible,
    }
    return jsonify(redact_costs(payload, g.current_user.role)), 200


@alerts_bp.post("/api/restaurants/<int:rid>/alerts/<path:key>/dismiss")
@require_role("owner", "manager")
@require_restaurant_access("rid")
def dismiss_alert(rid: int, key: str):
    date_str = request.args.get("date") or (request.get_json(silent=True) or {}).get("date")
    if date_str:
        try:
            target_date = date.fromisoformat(str(date_str).strip())
        except ValueError:
            return error_response("VALIDATION_ERROR", "Invalid 'date' (YYYY-MM-DD).", 400)
    else:
        target_date = _today_in_tz(g.restaurant.timezone)

    clean_key = key.strip()[:120]
    existing = (
        g.db.query(AlertDismissal)
        .filter(
            AlertDismissal.user_id == g.current_user.id,
            AlertDismissal.restaurant_id == rid,
            AlertDismissal.alert_key == clean_key,
            AlertDismissal.dismissed_for_date == target_date,
        )
        .first()
    )
    if not existing:
        g.db.add(
            AlertDismissal(
                user_id=g.current_user.id,
                restaurant_id=rid,
                alert_key=clean_key,
                dismissed_for_date=target_date,
            )
        )
        g.db.commit()

    return jsonify({"dismissed": True, "alert_key": clean_key, "date": target_date.isoformat()}), 200
