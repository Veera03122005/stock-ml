"""Supplier management and supplier order message routes (Addendum F4)."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import json
import re
from zoneinfo import ZoneInfo

from flask import Blueprint, g, jsonify, request
from sqlalchemy.exc import IntegrityError

from backend.auth.access import (
    error_response,
    redact_costs,
    require_restaurant_access,
    require_role,
)
from backend.ml.orders import generate_orders_for_restaurant
from backend.ml.units import format_qty, round_display_qty
from backend.models import AuditLog, ExternalCache, Item, PurchaseOrder, Supplier, User
from backend.routes.alerts import invalidate_operational_caches

suppliers_bp = Blueprint("suppliers", __name__)


def _today_in_tz(tz_name: str) -> date:
    try:
        return datetime.now(ZoneInfo(tz_name)).date()
    except Exception:
        return datetime.now(timezone.utc).date()


def _serialize_supplier(sup: Supplier) -> dict:
    return {
        "id": sup.id,
        "restaurant_id": sup.restaurant_id,
        "name": sup.name,
        "phone": sup.phone,
        "whatsapp_phone": sup.whatsapp_phone,
        "notes": sup.notes,
        "is_active": sup.is_active,
    }


def _format_qty(qty: float, unit: str = "kg") -> str:
    return format_qty(qty, unit, step_half_kg=True)


def _build_supplier_message(supplier_name: str, restaurant_name: str, for_date: date, lines: list[dict], sender_name: str) -> str:
    bullet_lines = "\n".join(
        f"• {ln['item_name']} – {_format_qty(ln['order_qty'], ln['unit'])} {ln['unit']}"
        for ln in lines
    )
    greeting = f"Hi {supplier_name}" if supplier_name != "No supplier set" else "Hello"
    return (
        f"{greeting}, order from {restaurant_name} for {for_date.isoformat()}:\n"
        f"{bullet_lines}\n"
        f"Please confirm. – {sender_name}"
    )


def _serialize_po(po: PurchaseOrder, supplier_name: str | None, sender_name: str | None) -> dict:
    try:
        lines = json.loads(po.lines_json or "[]")
    except Exception:
        lines = []
    return {
        "id": po.id,
        "restaurant_id": po.restaurant_id,
        "supplier_id": po.supplier_id,
        "supplier_name": supplier_name or "No supplier set",
        "for_date": po.for_date.isoformat(),
        "channel": po.channel,
        "lines": lines,
        "sent_by": po.sent_by,
        "sent_by_name": sender_name,
        "sent_at": po.sent_at.isoformat().replace("+00:00", "Z") if po.sent_at else None,
    }


@suppliers_bp.get("/api/restaurants/<int:rid>/suppliers")
@require_role("owner", "manager")
@require_restaurant_access("rid")
def list_suppliers(rid: int):
    include_inactive = request.args.get("include_inactive", "false").lower() == "true"
    q = g.db.query(Supplier).filter(Supplier.restaurant_id == rid)
    if not include_inactive:
        q = q.filter(Supplier.is_active.is_(True))
    rows = q.order_by(Supplier.id.asc()).all()
    return jsonify({"suppliers": [_serialize_supplier(s) for s in rows]}), 200


@suppliers_bp.post("/api/restaurants/<int:rid>/suppliers")
@require_role("owner")
@require_restaurant_access("rid")
def create_supplier(rid: int):
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    if not name:
        return error_response("VALIDATION_ERROR", "Supplier name is required.", 400)

    phone = re.sub(r"[^\d+]", "", str(data.get("phone") or "").strip())
    whatsapp_raw = str(data.get("whatsapp_phone") or "").strip()
    whatsapp_phone = re.sub(r"[^\d+]", "", whatsapp_raw) if whatsapp_raw else phone
    notes = str(data.get("notes") or "").strip() or None

    sup = Supplier(
        restaurant_id=rid,
        name=name[:120],
        phone=phone[:40] or None,
        whatsapp_phone=whatsapp_phone[:40] or None,
        notes=notes,
        is_active=True,
    )
    g.db.add(sup)
    g.db.flush()
    g.db.add(
        AuditLog(
            user_id=g.current_user.id,
            restaurant_id=rid,
            action="supplier_created",
            entity="suppliers",
            entity_id=sup.id,
            detail_json=json.dumps({"name": sup.name}),
            at=datetime.now(timezone.utc),
        )
    )
    g.db.commit()
    g.db.refresh(sup)
    return jsonify({"supplier": _serialize_supplier(sup)}), 201


@suppliers_bp.put("/api/restaurants/<int:rid>/suppliers/<int:sid>")
@require_role("owner")
@require_restaurant_access("rid")
def update_supplier(rid: int, sid: int):
    sup = (
        g.db.query(Supplier)
        .filter(Supplier.id == sid, Supplier.restaurant_id == rid)
        .first()
    )
    if not sup:
        return error_response("NOT_FOUND", "Supplier not found.", 404)

    data = request.get_json(silent=True) or {}
    if "name" in data:
        cleaned = (data.get("name") or "").strip()
        if not cleaned:
            return error_response("VALIDATION_ERROR", "Supplier name cannot be empty.", 400)
        sup.name = cleaned[:120]
    if "phone" in data:
        sup.phone = re.sub(r"[^\d+]", "", str(data.get("phone") or "").strip())[:40] or None
    if "whatsapp_phone" in data:
        sup.whatsapp_phone = re.sub(r"[^\d+]", "", str(data.get("whatsapp_phone") or "").strip())[:40] or None
    if "notes" in data:
        sup.notes = str(data.get("notes") or "").strip() or None
    if "is_active" in data:
        sup.is_active = bool(data["is_active"])

    g.db.add(
        AuditLog(
            user_id=g.current_user.id,
            restaurant_id=rid,
            action="supplier_updated",
            entity="suppliers",
            entity_id=sup.id,
            detail_json=json.dumps({"name": sup.name, "is_active": sup.is_active}),
            at=datetime.now(timezone.utc),
        )
    )
    g.db.commit()
    g.db.refresh(sup)
    return jsonify({"supplier": _serialize_supplier(sup)}), 200


@suppliers_bp.get("/api/restaurants/<int:rid>/orders/messages")
@require_role("owner", "manager")
@require_restaurant_access("rid")
def get_order_messages(rid: int):
    date_str = request.args.get("date")
    if date_str:
        try:
            for_date = date.fromisoformat(date_str.strip())
        except ValueError:
            return error_response("VALIDATION_ERROR", "Invalid 'date' (YYYY-MM-DD).", 400)
    else:
        for_date = _today_in_tz(g.restaurant.timezone) + timedelta(days=1)

    orders_payload = generate_orders_for_restaurant(db=g.db, restaurant=g.restaurant, for_date=for_date)
    items = g.db.query(Item).filter(Item.restaurant_id == rid).all()
    items_by_id = {it.id: it for it in items}
    suppliers_by_id = {
        s.id: s
        for s in g.db.query(Supplier).filter(Supplier.restaurant_id == rid, Supplier.is_active.is_(True)).all()
    }

    grouped: dict[int | None, list[dict]] = {}
    for line in orders_payload.get("orders", []):
        qty = float(line.get("order_qty") or 0.0)
        if qty <= 0:
            continue
        item = items_by_id.get(int(line["item_id"]))
        sid = item.supplier_id if (item and item.supplier_id in suppliers_by_id) else None
        grouped.setdefault(sid, []).append(
            {
                "item_id": int(line["item_id"]),
                "item_name": line["item_name"],
                "unit": line["unit"],
                "order_qty": round_display_qty(qty, line["unit"], step_half_kg=True),
            }
        )

    groups_out: list[dict] = []
    ordered_keys = sorted([k for k in grouped if k is not None]) + ([None] if None in grouped else [])
    for sid in ordered_keys:
        sup = suppliers_by_id.get(sid) if sid is not None else None
        sup_name = sup.name if sup else "No supplier set"
        lines = grouped[sid]
        groups_out.append(
            {
                "supplier_id": sid,
                "supplier_name": sup_name,
                "phone": sup.phone if sup else None,
                "whatsapp_phone": sup.whatsapp_phone if sup else None,
                "lines": lines,
                "message": _build_supplier_message(
                    sup_name, g.restaurant.name, for_date, lines, g.current_user.name
                ),
            }
        )

    return jsonify({"restaurant_id": rid, "for_date": for_date.isoformat(), "groups": groups_out}), 200


@suppliers_bp.get("/api/restaurants/<int:rid>/purchase-orders")
@require_role("owner", "manager")
@require_restaurant_access("rid")
def list_purchase_orders(rid: int):
    pos = (
        g.db.query(PurchaseOrder)
        .filter(PurchaseOrder.restaurant_id == rid)
        .order_by(PurchaseOrder.sent_at.desc(), PurchaseOrder.id.desc())
        .limit(50)
        .all()
    )
    suppliers = {s.id: s.name for s in g.db.query(Supplier).filter(Supplier.restaurant_id == rid).all()}
    users = {u.id: u.name for u in g.db.query(User).all()}
    return (
        jsonify(
            {
                "purchase_orders": [
                    _serialize_po(po, suppliers.get(po.supplier_id) if po.supplier_id else None, users.get(po.sent_by))
                    for po in pos
                ]
            }
        ),
        200,
    )


@suppliers_bp.post("/api/restaurants/<int:rid>/purchase-orders")
@require_role("owner", "manager")
@require_restaurant_access("rid")
def create_purchase_order(rid: int):
    data = request.get_json(silent=True) or {}
    channel = str(data.get("channel") or "").strip().lower()
    if channel not in ("whatsapp", "sms", "copy"):
        return error_response("VALIDATION_ERROR", "channel must be 'whatsapp', 'sms', or 'copy'.", 400)

    raw_date = str(data.get("for_date") or "").strip()
    try:
        for_date = date.fromisoformat(raw_date)
    except ValueError:
        return error_response("VALIDATION_ERROR", "Valid 'for_date' (YYYY-MM-DD) is required.", 400)

    supplier_id = data.get("supplier_id")
    supplier_name = None
    if supplier_id is not None:
        try:
            supplier_id = int(supplier_id)
        except (TypeError, ValueError):
            return error_response("VALIDATION_ERROR", "Invalid supplier_id.", 400)
        sup = (
            g.db.query(Supplier)
            .filter(Supplier.id == supplier_id, Supplier.restaurant_id == rid)
            .first()
        )
        if not sup:
            return error_response("NOT_FOUND", "Supplier not found in this restaurant.", 404)
        supplier_name = sup.name

    raw_lines = data.get("lines")
    if not isinstance(raw_lines, list) or len(raw_lines) == 0:
        return error_response("VALIDATION_ERROR", "'lines' must be a non-empty list.", 400)

    items_by_id = {
        it.id: it for it in g.db.query(Item).filter(Item.restaurant_id == rid).all()
    }
    clean_lines: list[dict] = []
    for ln in raw_lines:
        if not isinstance(ln, dict):
            return error_response("VALIDATION_ERROR", "Each line must be an object.", 400)
        try:
            item_id = int(ln["item_id"])
            qty = float(ln["qty"])
        except (KeyError, TypeError, ValueError):
            return error_response("VALIDATION_ERROR", "Each line requires numeric item_id and qty.", 400)
        if qty < 0:
            return error_response("VALIDATION_ERROR", "Quantity cannot be negative.", 400)
        item = items_by_id.get(item_id)
        if not item:
            return error_response("NOT_FOUND", f"Item {item_id} not found in this restaurant.", 404)
        clean_lines.append(
            {
                "item_id": item.id,
                "item_name": str(ln.get("item_name") or item.name),
                "unit": str(ln.get("unit") or item.unit),
                "qty": round(qty, 2),
            }
        )

    idempotency_key = str(data.get("idempotency_key") or "").strip()[:120]
    idem_cache_key = f"po_idem:{rid}:{idempotency_key}" if idempotency_key else None
    if idem_cache_key:
        cached_idem = (
            g.db.query(ExternalCache)
            .filter(ExternalCache.key == idem_cache_key)
            .first()
        )
        if cached_idem:
            try:
                existing_po_id = int(json.loads(cached_idem.payload_json).get("po_id"))
            except Exception:
                existing_po_id = None
            if existing_po_id:
                existing_po = (
                    g.db.query(PurchaseOrder)
                    .filter(PurchaseOrder.id == existing_po_id, PurchaseOrder.restaurant_id == rid)
                    .first()
                )
                if existing_po:
                    ex_sup_name = None
                    if existing_po.supplier_id:
                        ex_sup = g.db.query(Supplier).filter(Supplier.id == existing_po.supplier_id).first()
                        ex_sup_name = ex_sup.name if ex_sup else None
                    ex_user = g.db.query(User).filter(User.id == existing_po.sent_by).first()
                    return (
                        jsonify(
                            redact_costs(
                                {
                                    "purchase_order": _serialize_po(
                                        existing_po,
                                        ex_sup_name,
                                        ex_user.name if ex_user else g.current_user.name,
                                    ),
                                    "deduplicated": True,
                                },
                                g.current_user.role,
                            )
                        ),
                        200,
                    )

    now = datetime.now(timezone.utc)
    po = PurchaseOrder(
        restaurant_id=rid,
        supplier_id=supplier_id,
        for_date=for_date,
        lines_json=json.dumps(clean_lines),
        channel=channel,
        sent_by=g.current_user.id,
        sent_at=now,
    )
    g.db.add(po)
    g.db.flush()
    g.db.add(
        AuditLog(
            user_id=g.current_user.id,
            restaurant_id=rid,
            action="purchase_order_sent",
            entity="purchase_orders",
            entity_id=po.id,
            detail_json=json.dumps(
                {
                    "supplier_id": supplier_id,
                    "supplier_name": supplier_name or "No supplier set",
                    "for_date": for_date.isoformat(),
                    "channel": channel,
                    "line_count": len(clean_lines),
                }
            ),
            at=now,
        )
    )
    if idem_cache_key:
        existing_key_row = g.db.query(ExternalCache).filter(ExternalCache.key == idem_cache_key).first()
        if existing_key_row:
            existing_key_row.payload_json = json.dumps({"po_id": po.id})
            existing_key_row.fetched_at = now
        else:
            g.db.add(
                ExternalCache(
                    key=idem_cache_key,
                    payload_json=json.dumps({"po_id": po.id}),
                    fetched_at=now,
                )
            )
    invalidate_operational_caches(g.db, rid)
    try:
        g.db.commit()
    except IntegrityError:
        g.db.rollback()
        if idem_cache_key:
            cached_idem = g.db.query(ExternalCache).filter(ExternalCache.key == idem_cache_key).first()
            if cached_idem:
                existing_po_id = int(json.loads(cached_idem.payload_json).get("po_id") or 0)
                existing_po = (
                    g.db.query(PurchaseOrder)
                    .filter(PurchaseOrder.id == existing_po_id, PurchaseOrder.restaurant_id == rid)
                    .first()
                )
                if existing_po:
                    return (
                        jsonify(
                            redact_costs(
                                {
                                    "purchase_order": _serialize_po(existing_po, supplier_name, g.current_user.name),
                                    "deduplicated": True,
                                },
                                g.current_user.role,
                            )
                        ),
                        200,
                    )
        raise
    g.db.refresh(po)

    return jsonify(redact_costs({"purchase_order": _serialize_po(po, supplier_name, g.current_user.name)}, g.current_user.role)), 201
