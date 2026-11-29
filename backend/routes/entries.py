"""Daily entries, approvals, and post-approval corrections routes."""

from datetime import date, datetime, timedelta, timezone
import json
from zoneinfo import ZoneInfo

from flask import Blueprint, g, jsonify, request

from backend.auth.access import (
    error_response,
    require_auth,
    require_restaurant_access,
    require_role,
)
from backend.models import (
    AuditLog,
    DailyEntry,
    EntryCorrection,
    Item,
    Restaurant,
    RestaurantMember,
    ScaleReading,
)
from backend.routes.alerts import invalidate_operational_caches

entries_bp = Blueprint("entries", __name__)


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


def _serialize_entry(entry: DailyEntry, item: Item | None = None) -> dict:
    return {
        "id": entry.id,
        "restaurant_id": entry.restaurant_id,
        "item_id": entry.item_id,
        "item_name": item.name if item else None,
        "unit": item.unit if item else None,
        "entry_date": entry.entry_date.isoformat(),
        "opening": entry.opening,
        "delivered": entry.delivered,
        "closing": entry.closing,
        "wasted": entry.wasted,
        "consumption": entry.consumption,
        "status": entry.status,
        "opening_source": getattr(entry, "opening_source", "manual"),
        "closing_source": getattr(entry, "closing_source", "manual"),
        "opening_reading_id": getattr(entry, "opening_reading_id", None),
        "closing_reading_id": getattr(entry, "closing_reading_id", None),
        "entered_by": entry.entered_by,
        "entered_by_role": entry.entered_by_role,
        "approved_by": entry.approved_by,
        "approved_at": (
            entry.approved_at.isoformat().replace("+00:00", "Z")
            if entry.approved_at
            else None
        ),
        "created_at": (
            entry.created_at.isoformat().replace("+00:00", "Z")
            if entry.created_at
            else None
        ),
        "updated_at": (
            entry.updated_at.isoformat().replace("+00:00", "Z")
            if entry.updated_at
            else None
        ),
    }


def _yesterday_closing(db, restaurant_id: int, item_id: int, target_date: date) -> float | None:
    prev_day = target_date - timedelta(days=1)
    exact = (
        db.query(DailyEntry)
        .filter(
            DailyEntry.restaurant_id == restaurant_id,
            DailyEntry.item_id == item_id,
            DailyEntry.entry_date == prev_day,
        )
        .first()
    )
    if exact:
        return float(exact.closing)
    latest = (
        db.query(DailyEntry)
        .filter(
            DailyEntry.restaurant_id == restaurant_id,
            DailyEntry.item_id == item_id,
            DailyEntry.entry_date < target_date,
        )
        .order_by(DailyEntry.entry_date.desc())
        .first()
    )
    return float(latest.closing) if latest else None


@entries_bp.get("/api/restaurants/<int:rid>/entries")
@require_role("owner", "manager", "staff")
@require_restaurant_access("rid")
def list_entries(rid: int):
    q = (
        g.db.query(DailyEntry, Item)
        .join(Item, Item.id == DailyEntry.item_id)
        .filter(DailyEntry.restaurant_id == rid)
    )
    if g.current_user.role == "staff":
        q = q.filter(DailyEntry.entered_by == g.current_user.id)

    date_str = request.args.get("date")
    from_str = request.args.get("from")
    to_str = request.args.get("to")
    item_str = request.args.get("item")

    parsed_date = _parse_iso_date(date_str)
    if date_str and not parsed_date:
        return error_response("VALIDATION_ERROR", "Invalid 'date' parameter (YYYY-MM-DD).", 400)
    if parsed_date:
        q = q.filter(DailyEntry.entry_date == parsed_date)

    if from_str:
        parsed_from = _parse_iso_date(from_str)
        if not parsed_from:
            return error_response("VALIDATION_ERROR", "Invalid 'from' parameter (YYYY-MM-DD).", 400)
        q = q.filter(DailyEntry.entry_date >= parsed_from)

    if to_str:
        parsed_to = _parse_iso_date(to_str)
        if not parsed_to:
            return error_response("VALIDATION_ERROR", "Invalid 'to' parameter (YYYY-MM-DD).", 400)
        q = q.filter(DailyEntry.entry_date <= parsed_to)

    if item_str:
        try:
            q = q.filter(DailyEntry.item_id == int(item_str))
        except ValueError:
            return error_response("VALIDATION_ERROR", "Invalid 'item' parameter.", 400)

    rows = q.order_by(DailyEntry.entry_date.desc(), DailyEntry.item_id.asc()).all()
    entries = [_serialize_entry(e, item) for e, item in rows]

    items_meta = []
    if parsed_date:
        active_items = (
            g.db.query(Item)
            .filter(Item.restaurant_id == rid, Item.is_active.is_(True))
            .order_by(Item.id.asc())
            .all()
        )
        for it in active_items:
            items_meta.append(
                {
                    "item_id": it.id,
                    "name": it.name,
                    "unit": it.unit,
                    "shelf_life_days": it.shelf_life_days,
                    "delivery_gap_days": it.delivery_gap_days,
                    "yesterday_closing": _yesterday_closing(g.db, rid, it.id, parsed_date),
                }
            )

    return jsonify({"entries": entries, "items_meta": items_meta, "today": _today_in_tz(g.restaurant.timezone).isoformat()}), 200


@entries_bp.post("/api/restaurants/<int:rid>/entries")
@require_role("owner", "manager", "staff")
@require_restaurant_access("rid")
def bulk_save_entries(rid: int):
    data = request.get_json(silent=True) or {}
    entry_date = _parse_iso_date(data.get("entry_date"))
    if not entry_date:
        return error_response("VALIDATION_ERROR", "Valid 'entry_date' (YYYY-MM-DD) is required.", 400)

    items_payload = data.get("entries")
    if not isinstance(items_payload, list):
        return error_response("VALIDATION_ERROR", "'entries' must be a list.", 400)

    today_tz = _today_in_tz(g.restaurant.timezone)
    user = g.current_user

    if user.role == "staff" and entry_date != today_tz:
        return error_response(
            "FORBIDDEN",
            "Staff can only enter or overwrite stock for today.",
            403,
        )

    active_items = {
        it.id: it
        for it in g.db.query(Item).filter(Item.restaurant_id == rid).all()
    }

    saved_entries: list[tuple[DailyEntry, Item]] = []
    readings_to_mark_used: list[tuple[DailyEntry, ScaleReading]] = []
    warnings: list[dict] = []
    is_sensor_rest = getattr(g.restaurant, "entry_mode", "manual") == "sensor"

    def _resolve_scale_source(field_name: str, field_val: float, raw_src, raw_rid, item_obj: Item):
        if not is_sensor_rest or item_obj.unit != "kg":
            return "manual", None, None
        if str(raw_src or "manual").strip().lower() != "scale" or raw_rid is None:
            return "manual", None, None
        try:
            sr_id = int(raw_rid)
        except (TypeError, ValueError):
            return "manual", None, None
        sr = (
            g.db.query(ScaleReading)
            .filter(
                ScaleReading.id == sr_id,
                ScaleReading.restaurant_id == rid,
                ScaleReading.item_id == item_obj.id,
                ScaleReading.field == field_name,
                ScaleReading.status != "dismissed",
            )
            .first()
        )
        if not sr or abs(field_val - float(sr.weight_kg)) > 1e-4:
            return "manual", None, None
        return "scale", sr.id, sr

    for row in items_payload:
        try:
            item_id = int(row["item_id"])
            opening = float(row["opening"])
            delivered = float(row.get("delivered", 0.0))
            closing = float(row["closing"])
            wasted = float(row.get("wasted", 0.0))
        except (KeyError, TypeError, ValueError):
            g.db.rollback()
            return error_response(
                "VALIDATION_ERROR",
                "Each entry requires numeric item_id, opening, delivered, closing, wasted.",
                400,
            )

        item = active_items.get(item_id)
        if not item:
            g.db.rollback()
            return error_response("NOT_FOUND", f"Item {item_id} not found in this restaurant.", 404)

        if opening < 0 or delivered < 0 or closing < 0 or wasted < 0:
            g.db.rollback()
            return error_response("VALIDATION_ERROR", "Quantities cannot be negative.", 400)

        consumption = round(opening + delivered - closing - wasted, 4)
        if consumption < 0:
            g.db.rollback()
            return error_response(
                "NEGATIVE_CONSUMPTION",
                f"Computed consumption ({consumption}) is negative for {item.name}.",
                400,
                {"item_id": item_id, "consumption": consumption},
            )

        open_src, open_rid, open_sr = _resolve_scale_source(
            "opening", opening, row.get("opening_source"), row.get("opening_reading_id"), item
        )
        close_src, close_rid, close_sr = _resolve_scale_source(
            "closing", closing, row.get("closing_source"), row.get("closing_reading_id"), item
        )

        y_close = _yesterday_closing(g.db, rid, item_id, entry_date)
        if y_close is not None and y_close > 0 and abs(opening - y_close) / y_close > 0.05:
            warnings.append(
                {
                    "item_id": item_id,
                    "code": "OPENING_MISMATCH",
                    "message": f"Opening ({opening}) differs from yesterday's closing ({y_close}) by more than 5%.",
                }
            )

        existing = (
            g.db.query(DailyEntry)
            .filter(
                DailyEntry.restaurant_id == rid,
                DailyEntry.item_id == item_id,
                DailyEntry.entry_date == entry_date,
            )
            .first()
        )
        if existing:
            if existing.status == "approved":
                g.db.rollback()
                return error_response(
                    "ALREADY_APPROVED",
                    f"Entry for {item.name} on {entry_date.isoformat()} is already approved.",
                    409,
                )
            if user.role == "staff" and (
                existing.entered_by != user.id or entry_date != today_tz
            ):
                g.db.rollback()
                return error_response(
                    "FORBIDDEN",
                    "Staff can only overwrite their own submitted entry for today.",
                    403,
                )
            existing.opening = opening
            existing.delivered = delivered
            existing.closing = closing
            existing.wasted = wasted
            existing.consumption = consumption
            existing.opening_source = open_src
            existing.closing_source = close_src
            existing.opening_reading_id = open_rid
            existing.closing_reading_id = close_rid
            existing.updated_at = datetime.now(timezone.utc)
            saved_entries.append((existing, item))
            if open_sr:
                readings_to_mark_used.append((existing, open_sr))
            if close_sr:
                readings_to_mark_used.append((existing, close_sr))
        else:
            entry = DailyEntry(
                restaurant_id=rid,
                item_id=item_id,
                entry_date=entry_date,
                opening=opening,
                delivered=delivered,
                closing=closing,
                wasted=wasted,
                consumption=consumption,
                status="submitted",
                entered_by=user.id,
                entered_by_role=user.role,
                opening_source=open_src,
                closing_source=close_src,
                opening_reading_id=open_rid,
                closing_reading_id=close_rid,
            )
            g.db.add(entry)
            saved_entries.append((entry, item))
            if open_sr:
                readings_to_mark_used.append((entry, open_sr))
            if close_sr:
                readings_to_mark_used.append((entry, close_sr))

    if saved_entries:
        g.db.flush()
        now = datetime.now(timezone.utc)
        for target_entry, sr_obj in readings_to_mark_used:
            sr_obj.status = "used"
            sr_obj.used_entry_id = target_entry.id
            sr_obj.used_by = user.id
            sr_obj.used_at = now
        g.db.add(
            AuditLog(
                user_id=user.id,
                restaurant_id=rid,
                action="entries_saved",
                entity="daily_entries",
                entity_id=saved_entries[0][0].id if len(saved_entries) == 1 else None,
                detail_json=json.dumps(
                    {
                        "entry_date": entry_date.isoformat(),
                        "count": len(saved_entries),
                        "entry_ids": [e.id for e, _ in saved_entries],
                        "item_ids": [it.id for _, it in saved_entries],
                        "role": user.role,
                    }
                ),
                at=now,
            )
        )

    invalidate_operational_caches(g.db, rid)
    g.db.commit()
    for entry, _ in saved_entries:
        g.db.refresh(entry)

    return (
        jsonify(
            {
                "entries": [_serialize_entry(e, it) for e, it in saved_entries],
                "warnings": warnings,
            }
        ),
        201,
    )


@entries_bp.put("/api/entries/<int:eid>")
@require_auth
def update_entry(eid: int):
    entry = g.db.query(DailyEntry).filter(DailyEntry.id == eid).first()
    if not entry:
        return error_response("NOT_FOUND", "Entry not found.", 404)

    restaurant = g.db.query(Restaurant).filter(Restaurant.id == entry.restaurant_id).first()
    if not restaurant:
        return error_response("NOT_FOUND", "Restaurant not found.", 404)

    user = g.current_user
    if user.role == "owner":
        if restaurant.owner_id != user.id:
            return error_response("FORBIDDEN", "You do not have access to this restaurant.", 403)
    else:
        membership = (
            g.db.query(RestaurantMember)
            .filter(RestaurantMember.user_id == user.id)
            .first()
        )
        if not membership or membership.restaurant_id != restaurant.id:
            return error_response("FORBIDDEN", "You do not have access to this restaurant.", 403)

    if user.role == "staff":
        if entry.entered_by != user.id:
            return error_response("FORBIDDEN", "Staff can only edit their own entries.", 403)
        if entry.status != "submitted":
            return error_response("FORBIDDEN", "Approved entries cannot be edited by staff.", 403)
        if entry.entry_date != _today_in_tz(restaurant.timezone):
            return error_response("FORBIDDEN", "Staff can only edit today's entries.", 403)

    data = request.get_json(silent=True) or {}
    try:
        new_opening = float(data["opening"]) if "opening" in data else entry.opening
        new_delivered = float(data["delivered"]) if "delivered" in data else entry.delivered
        new_closing = float(data["closing"]) if "closing" in data else entry.closing
        new_wasted = float(data["wasted"]) if "wasted" in data else entry.wasted
    except (TypeError, ValueError):
        return error_response("VALIDATION_ERROR", "Quantities must be numeric.", 400)

    if new_opening < 0 or new_delivered < 0 or new_closing < 0 or new_wasted < 0:
        return error_response("VALIDATION_ERROR", "Quantities cannot be negative.", 400)

    new_consumption = round(new_opening + new_delivered - new_closing - new_wasted, 4)
    if new_consumption < 0:
        return error_response(
            "NEGATIVE_CONSUMPTION",
            f"Computed consumption ({new_consumption}) cannot be negative.",
            400,
        )

    if entry.status == "approved":
        reason = (data.get("reason") or "").strip()
        if not reason:
            return error_response(
                "REASON_REQUIRED",
                "A reason is required to correct an approved entry.",
                400,
            )
        field_updates = {
            "opening": (entry.opening, new_opening),
            "delivered": (entry.delivered, new_delivered),
            "closing": (entry.closing, new_closing),
            "wasted": (entry.wasted, new_wasted),
        }
        for field, (old_v, new_v) in field_updates.items():
            if old_v != new_v:
                g.db.add(
                    EntryCorrection(
                        entry_id=entry.id,
                        field=field,
                        old_value=old_v,
                        new_value=new_v,
                        reason=reason,
                        corrected_by=user.id,
                        corrected_at=datetime.now(timezone.utc),
                    )
                )
                g.db.add(
                    AuditLog(
                        user_id=user.id,
                        restaurant_id=entry.restaurant_id,
                        action="entry_corrected",
                        entity="daily_entries",
                        entity_id=entry.id,
                        detail_json=json.dumps(
                            {
                                "field": field,
                                "old_value": old_v,
                                "new_value": new_v,
                                "reason": reason,
                            }
                        ),
                        at=datetime.now(timezone.utc),
                    )
                )

    else:
        changes = {}
        for field, (old_v, new_v) in (
            ("opening", (entry.opening, new_opening)),
            ("delivered", (entry.delivered, new_delivered)),
            ("closing", (entry.closing, new_closing)),
            ("wasted", (entry.wasted, new_wasted)),
        ):
            if old_v != new_v:
                changes[field] = {"old": old_v, "new": new_v}
        g.db.add(
            AuditLog(
                user_id=user.id,
                restaurant_id=entry.restaurant_id,
                action="entry_updated",
                entity="daily_entries",
                entity_id=entry.id,
                detail_json=json.dumps(
                    {
                        "entry_date": entry.entry_date.isoformat(),
                        "item_id": entry.item_id,
                        "role": user.role,
                        "changes": changes,
                    }
                ),
                at=datetime.now(timezone.utc),
            )
        )

    entry.opening = new_opening
    entry.delivered = new_delivered
    entry.closing = new_closing
    entry.wasted = new_wasted
    entry.consumption = new_consumption
    entry.updated_at = datetime.now(timezone.utc)

    warnings = []
    y_close = _yesterday_closing(g.db, entry.restaurant_id, entry.item_id, entry.entry_date)
    if y_close is not None and y_close > 0 and abs(new_opening - y_close) / y_close > 0.05:
        warnings.append(
            {
                "item_id": entry.item_id,
                "code": "OPENING_MISMATCH",
                "message": f"Opening ({new_opening}) differs from yesterday's closing ({y_close}) by more than 5%.",
            }
        )

    invalidate_operational_caches(g.db, entry.restaurant_id)
    g.db.commit()
    g.db.refresh(entry)
    item = g.db.query(Item).filter(Item.id == entry.item_id).first()
    return jsonify({"entry": _serialize_entry(entry, item), "warnings": warnings}), 200


@entries_bp.post("/api/restaurants/<int:rid>/entries/approve")
@require_role("owner", "manager")
@require_restaurant_access("rid")
def approve_entries(rid: int):
    data = request.get_json(silent=True) or {}
    date_str = data.get("date")
    entry_ids = data.get("entry_ids")

    q = g.db.query(DailyEntry).filter(
        DailyEntry.restaurant_id == rid, DailyEntry.status == "submitted"
    )
    if date_str is not None:
        parsed = _parse_iso_date(str(date_str))
        if not parsed:
            return error_response("VALIDATION_ERROR", "Invalid 'date' (YYYY-MM-DD).", 400)
        q = q.filter(DailyEntry.entry_date == parsed)
    elif isinstance(entry_ids, list):
        if not entry_ids:
            return jsonify({"approved_count": 0, "entry_ids": []}), 200
        q = q.filter(DailyEntry.id.in_([int(eid) for eid in entry_ids]))
    else:
        return error_response("VALIDATION_ERROR", "Provide 'date' or 'entry_ids'.", 400)

    to_approve = q.all()
    now = datetime.now(timezone.utc)
    approved_ids = []
    for entry in to_approve:
        entry.status = "approved"
        entry.approved_by = g.current_user.id
        entry.approved_at = now
        approved_ids.append(entry.id)

    if approved_ids:
        g.db.add(
            AuditLog(
                user_id=g.current_user.id,
                restaurant_id=rid,
                action="entries_approved",
                entity="daily_entries",
                entity_id=None,
                detail_json=json.dumps({"entry_ids": approved_ids}),
                at=now,
            )
        )

    invalidate_operational_caches(g.db, rid)
    g.db.commit()
    return jsonify({"approved_count": len(approved_ids), "entry_ids": approved_ids}), 200
