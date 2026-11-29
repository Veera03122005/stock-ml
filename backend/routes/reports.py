"""Reports, audit log, and evaluation routes."""

import csv
from datetime import date, datetime, timedelta, timezone
import json
from zoneinfo import ZoneInfo

from flask import Blueprint, g, jsonify, request, send_from_directory

from backend.auth.access import (
    error_response,
    redact_costs,
    require_restaurant_access,
    require_role,
)
from backend.config import Config, get_device_offline_minutes
from backend.models import AuditLog, DailyEntry, Device, Item, ScaleReading, User

reports_bp = Blueprint("reports", __name__)


def _today_in_tz(tz_name: str) -> date:
    try:
        return datetime.now(ZoneInfo(tz_name)).date()
    except Exception:
        return datetime.now(timezone.utc).date()


def _parse_iso_date(val: str | None) -> date | None:
    if not val:
        return None
    try:
        return date.fromisoformat(val.strip())
    except ValueError:
        return None


def _read_csv_table(path) -> list[dict]:
    if not path.is_file():
        return []
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        rows = []
        for row in reader:
            parsed = {}
            for k, v in row.items():
                if v is None or v == "":
                    parsed[k] = v
                    continue
                try:
                    parsed[k] = float(v) if ("." in v or "e" in v.lower()) else int(v)
                except ValueError:
                    parsed[k] = v
            rows.append(parsed)
        return rows


@reports_bp.get("/api/restaurants/<int:rid>/reports/summary")
@require_role("owner", "manager")
@require_restaurant_access("rid")
def report_summary(rid: int):
    today_tz = _today_in_tz(g.restaurant.timezone)
    from_str = request.args.get("from")
    to_str = request.args.get("to")

    to_date = _parse_iso_date(to_str) if to_str else today_tz
    from_date = _parse_iso_date(from_str) if from_str else (to_date - timedelta(days=30) if to_date else None)
    if (from_str and not from_date) or (to_str and not to_date):
        return error_response("VALIDATION_ERROR", "Invalid 'from' or 'to' date (YYYY-MM-DD).", 400)

    pending_count = (
        g.db.query(DailyEntry)
        .filter(DailyEntry.restaurant_id == rid, DailyEntry.status == "submitted")
        .count()
    )

    rows = (
        g.db.query(DailyEntry, Item)
        .join(Item, Item.id == DailyEntry.item_id)
        .filter(
            DailyEntry.restaurant_id == rid,
            DailyEntry.entry_date >= from_date,
            DailyEntry.entry_date <= to_date,
        )
        .order_by(DailyEntry.entry_date.asc(), Item.id.asc())
        .all()
    )

    total_cons = 0.0
    total_waste = 0.0
    total_food_cost = 0.0
    total_waste_cost = 0.0

    by_item_map: dict[int, dict] = {}
    daily_map: dict[str, dict] = {}

    for entry, item in rows:
        fc = entry.consumption * item.cost_per_unit
        wc = entry.wasted * item.cost_per_unit
        total_cons += entry.consumption
        total_waste += entry.wasted
        total_food_cost += fc
        total_waste_cost += wc

        if item.id not in by_item_map:
            by_item_map[item.id] = {
                "item_id": item.id,
                "item_name": item.name,
                "unit": item.unit,
                "consumption_qty": 0.0,
                "waste_qty": 0.0,
                "food_cost": 0.0,
                "waste_cost": 0.0,
            }
        bi = by_item_map[item.id]
        bi["consumption_qty"] = round(bi["consumption_qty"] + entry.consumption, 2)
        bi["waste_qty"] = round(bi["waste_qty"] + entry.wasted, 2)
        bi["food_cost"] = round(bi["food_cost"] + fc, 2)
        bi["waste_cost"] = round(bi["waste_cost"] + wc, 2)

        d_key = entry.entry_date.isoformat()
        if d_key not in daily_map:
            daily_map[d_key] = {
                "date": d_key,
                "consumption_qty": 0.0,
                "waste_qty": 0.0,
                "food_cost": 0.0,
                "waste_cost": 0.0,
            }
        dt = daily_map[d_key]
        dt["consumption_qty"] = round(dt["consumption_qty"] + entry.consumption, 2)
        dt["waste_qty"] = round(dt["waste_qty"] + entry.wasted, 2)
        dt["food_cost"] = round(dt["food_cost"] + fc, 2)
        dt["waste_cost"] = round(dt["waste_cost"] + wc, 2)

    total_food_cost = round(total_food_cost, 2)
    total_waste_cost = round(total_waste_cost, 2)
    waste_pct = round((total_waste_cost / total_food_cost) * 100, 2) if total_food_cost > 0 else 0.0

    payload = {
        "restaurant_id": rid,
        "from": from_date.isoformat(),
        "to": to_date.isoformat(),
        "pending_approvals_count": pending_count,
        "totals": {
            "consumption_qty": round(total_cons, 2),
            "waste_qty": round(total_waste, 2),
            "food_cost": total_food_cost,
            "waste_cost": total_waste_cost,
            "waste_pct_of_food_cost": waste_pct,
        },
        "by_item": list(by_item_map.values()),
        "daily_trend": list(daily_map.values()),
    }
    if getattr(g.restaurant, "entry_mode", "manual") == "sensor":
        now_utc = datetime.now(timezone.utc)
        devs = (
            g.db.query(Device)
            .filter(Device.restaurant_id == rid)
            .order_by(Device.id.asc())
            .all()
        )
        online_cnt = 0
        dev_list = []
        offline_secs = get_device_offline_minutes() * 60
        for d in devs:
            seen = (
                (d.last_seen_at if d.last_seen_at.tzinfo else d.last_seen_at.replace(tzinfo=timezone.utc))
                if d.last_seen_at
                else None
            )
            is_on = bool(d.is_active and seen and (now_utc - seen).total_seconds() <= offline_secs)
            if is_on:
                online_cnt += 1
            dev_list.append(
                {
                    "id": d.id,
                    "device_code": d.device_code,
                    "name": d.name,
                    "is_active": d.is_active,
                    "online": is_on,
                    "last_seen_at": seen.isoformat().replace("+00:00", "Z") if seen else None,
                }
            )
        readings_today = (
            g.db.query(ScaleReading)
            .filter(ScaleReading.restaurant_id == rid, ScaleReading.entry_date == today_tz)
            .count()
        )
        week_start = today_tz - timedelta(days=6)
        kg_entries = (
            g.db.query(DailyEntry)
            .join(Item, Item.id == DailyEntry.item_id)
            .filter(
                DailyEntry.restaurant_id == rid,
                Item.unit == "kg",
                DailyEntry.entry_date >= week_start,
                DailyEntry.entry_date <= today_tz,
            )
            .all()
        )
        total_slots = 2 * len(kg_entries)
        scale_slots = sum(
            (1 if getattr(e, "opening_source", "manual") == "scale" else 0)
            + (1 if getattr(e, "closing_source", "manual") == "scale" else 0)
            for e in kg_entries
        )
        coverage_pct = round((scale_slots / total_slots) * 100.0, 1) if total_slots > 0 else 0.0
        payload["sensor"] = {
            "devices_total": len(devs),
            "devices_online": online_cnt,
            "readings_today": readings_today,
            "scale_coverage_pct": coverage_pct,
            "devices": dev_list,
        }
    return jsonify(redact_costs(payload, g.current_user.role)), 200


def _format_audit_label(action: str, detail: dict) -> str:
    if action == "entries_saved":
        cnt = detail.get("count")
        dt = detail.get("entry_date")
        suffix = f" ({cnt} items{f' for {dt}' if dt else ''})" if cnt else ""
        return f"Stock entries saved{suffix}"
    if action == "entry_updated":
        dt = detail.get("entry_date")
        return f"Stock entry updated{f' for {dt}' if dt else ''}"
    if action == "entries_approved":
        ids = detail.get("entry_ids") or []
        return f"Entries approved ({len(ids)})" if ids else "Entries approved"
    if action == "entry_corrected":
        field = detail.get("field")
        reason = detail.get("reason")
        extra = f" ({field})" if field else ""
        note = f" — {reason}" if reason else ""
        return f"Approved entry corrected{extra}{note}"
    if action == "purchase_order_sent":
        ch = str(detail.get("channel") or "").lower()
        sup = detail.get("supplier_name")
        ch_lbl = "WhatsApp" if ch == "whatsapp" else ("SMS" if ch == "sms" else ("clipboard copy" if ch == "copy" else ch.upper() or "channel"))
        return f"Order sent via {ch_lbl}{f' to {sup}' if sup else ''}"
    if action == "import":
        cnt = detail.get("saved_count")
        fn = detail.get("filename")
        return f"Stock import committed ({cnt} saved){f' · {fn}' if fn else ''}" if cnt is not None else "Stock import committed"
    if action == "item_created":
        name = detail.get("name")
        return f"Item added{f': {name}' if name else ''}"
    if action == "scale_reading_received":
        item_name = detail.get("item_name") or "item"
        field = detail.get("field") or "stock"
        wkg = detail.get("weight_kg")
        dev = detail.get("device_code")
        return f"Scale {field} received: {item_name} ({wkg} kg){f' · {dev}' if dev else ''}"
    if action in ("device_created", "device_updated", "device_token_rotated"):
        code = detail.get("device_code") or "device"
        verb = "registered" if action == "device_created" else ("token rotated" if action == "device_token_rotated" else "updated")
        return f"Scale {code} {verb}"
    return action.replace("_", " ").capitalize()


@reports_bp.get("/api/restaurants/<int:rid>/audit")
@require_role("owner", "manager")
@require_restaurant_access("rid")
def restaurant_audit(rid: int):
    q = g.db.query(AuditLog).filter(AuditLog.restaurant_id == rid)
    from_str = request.args.get("from")
    to_str = request.args.get("to")
    if from_str:
        parsed_from = _parse_iso_date(from_str)
        if not parsed_from:
            return error_response("VALIDATION_ERROR", "Invalid 'from' date.", 400)
        start_dt = datetime.combine(parsed_from, datetime.min.time(), tzinfo=timezone.utc)
        q = q.filter(AuditLog.at >= start_dt)
    if to_str:
        parsed_to = _parse_iso_date(to_str)
        if not parsed_to:
            return error_response("VALIDATION_ERROR", "Invalid 'to' date.", 400)
        end_dt = datetime.combine(parsed_to, datetime.max.time(), tzinfo=timezone.utc)
        q = q.filter(AuditLog.at <= end_dt)
    rows = q.order_by(AuditLog.at.desc(), AuditLog.id.desc()).limit(200).all()
    user_ids = {r.user_id for r in rows if r.user_id is not None}
    users_by_id = (
        {u.id: u.name for u in g.db.query(User).filter(User.id.in_(user_ids)).all()}
        if user_ids
        else {}
    )
    logs = []
    for row in rows:
        try:
            detail = json.loads(row.detail_json) if row.detail_json else {}
        except Exception:
            detail = {}
        logs.append(
            {
                "id": row.id,
                "user_id": row.user_id,
                "user_name": users_by_id.get(row.user_id) if row.user_id is not None else None,
                "restaurant_id": row.restaurant_id,
                "action": row.action,
                "label": _format_audit_label(row.action, detail),
                "entity": row.entity,
                "entity_id": row.entity_id,
                "detail": detail,
                "at": row.at.isoformat().replace("+00:00", "Z") if row.at else None,
            }
        )
    return jsonify({"logs": logs}), 200


@reports_bp.get("/api/evaluation")
@require_role("owner")
def get_evaluation():
    tables_dir = Config.RESULTS_DIR / "tables"
    charts_dir = Config.RESULTS_DIR / "charts"
    results_md_path = Config.RESULTS_DIR / "RESULTS.md"

    tables = {
        "forecast_metrics": _read_csv_table(tables_dir / "forecast_metrics.csv"),
        "waste_metrics": _read_csv_table(tables_dir / "waste_metrics.csv"),
        "cold_start": _read_csv_table(tables_dir / "cold_start.csv"),
        "order_simulation": _read_csv_table(tables_dir / "order_simulation.csv"),
    }

    charts = []
    if charts_dir.is_dir():
        for png in sorted(charts_dir.glob("*.png")):
            charts.append(
                {
                    "name": png.stem,
                    "title": png.stem.replace("_", " ").title(),
                    "url": f"/api/evaluation/charts/{png.name}",
                }
            )

    results_md = ""
    if results_md_path.is_file():
        results_md = results_md_path.read_text(encoding="utf-8")

    return (
        jsonify(
            {
                "disclaimer": "The demo restaurant's 200-day history is synthetic. Weather and holidays are real.",
                "tables": tables,
                "charts": charts,
                "results_markdown": results_md,
            }
        ),
        200,
    )


@reports_bp.get("/api/evaluation/charts/<path:filename>")
@require_role("owner")
def get_evaluation_chart(filename: str):
    charts_dir = Config.RESULTS_DIR / "charts"
    target = charts_dir / filename
    if not target.is_file():
        return error_response("NOT_FOUND", "Chart not found.", 404)
    return send_from_directory(charts_dir, filename)
