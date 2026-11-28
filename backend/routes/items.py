"""Item management routes (Owner full access, Manager view-only without cost)."""

from datetime import datetime, timezone
import json
from flask import Blueprint, g, jsonify, request

from backend.auth.access import (
    error_response,
    redact_costs,
    require_restaurant_access,
    require_role,
)
from backend.models import AuditLog, Item, Supplier

items_bp = Blueprint("items", __name__)


def _serialize_item(item: Item) -> dict:
    return {
        "id": item.id,
        "restaurant_id": item.restaurant_id,
        "name": item.name,
        "unit": item.unit,
        "shelf_life_days": item.shelf_life_days,
        "delivery_gap_days": item.delivery_gap_days,
        "cost_per_unit": item.cost_per_unit,
        "supplier_id": item.supplier_id,
        "supplier_name": item.supplier.name if item.supplier else None,
        "is_active": item.is_active,
    }


@items_bp.get("/api/restaurants/<int:rid>/items")
@require_role("owner", "manager")
@require_restaurant_access("rid")
def list_items(rid: int):
    include_inactive = request.args.get("include_inactive", "false").lower() == "true"
    q = g.db.query(Item).filter(Item.restaurant_id == rid)
    if not include_inactive:
        q = q.filter(Item.is_active.is_(True))
    items = q.order_by(Item.id.asc()).all()
    payload = {"items": [_serialize_item(i) for i in items]}
    return jsonify(redact_costs(payload, g.current_user.role)), 200


@items_bp.post("/api/restaurants/<int:rid>/items")
@require_role("owner")
@require_restaurant_access("rid")
def create_item(rid: int):
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    unit = (data.get("unit") or "").strip()
    if not name or unit not in ("kg", "L", "pcs"):
        return error_response("VALIDATION_ERROR", "Valid name and unit (kg|L|pcs) required.", 400)

    try:
        shelf_life = int(data.get("shelf_life_days", 1))
        delivery_gap = int(data.get("delivery_gap_days", 1))
        cost = float(data.get("cost_per_unit", 0.0))
    except (TypeError, ValueError):
        return error_response("VALIDATION_ERROR", "Numeric fields are invalid.", 400)

    if shelf_life < 1 or delivery_gap < 1 or cost < 0:
        return error_response(
            "VALIDATION_ERROR",
            "shelf_life_days >= 1, delivery_gap_days >= 1, and cost_per_unit >= 0 are required.",
            400,
        )

    supplier_id = data.get("supplier_id")
    if supplier_id is not None and supplier_id != "":
        try:
            supplier_id = int(supplier_id)
        except (TypeError, ValueError):
            return error_response("VALIDATION_ERROR", "Invalid supplier_id.", 400)
        sup = g.db.query(Supplier).filter(Supplier.id == supplier_id, Supplier.restaurant_id == rid).first()
        if not sup:
            return error_response("NOT_FOUND", "Supplier not found in this restaurant.", 404)
    else:
        supplier_id = None

    item = Item(
        restaurant_id=rid,
        name=name,
        unit=unit,
        shelf_life_days=shelf_life,
        delivery_gap_days=delivery_gap,
        cost_per_unit=cost,
        supplier_id=supplier_id,
        is_active=True,
    )
    g.db.add(item)
    g.db.flush()
    g.db.add(
        AuditLog(
            user_id=g.current_user.id,
            restaurant_id=rid,
            action="item_created",
            entity="items",
            entity_id=item.id,
            detail_json=json.dumps({"name": item.name, "unit": item.unit}),
            at=datetime.now(timezone.utc),
        )
    )
    g.db.commit()
    g.db.refresh(item)
    return jsonify({"item": _serialize_item(item)}), 201


@items_bp.put("/api/restaurants/<int:rid>/items/<int:item_id>")
@require_role("owner")
@require_restaurant_access("rid")
def update_item(rid: int, item_id: int):
    item = (
        g.db.query(Item)
        .filter(Item.id == item_id, Item.restaurant_id == rid)
        .first()
    )
    if not item:
        return error_response("NOT_FOUND", "Item not found.", 404)
    data = request.get_json(silent=True) or {}
    if "name" in data:
        if not (data["name"] or "").strip():
            return error_response("VALIDATION_ERROR", "Item name cannot be empty.", 400)
        item.name = data["name"].strip()
    if "unit" in data:
        if data["unit"] not in ("kg", "L", "pcs"):
            return error_response("VALIDATION_ERROR", "unit must be kg, L, or pcs.", 400)
        item.unit = data["unit"]
    if "shelf_life_days" in data:
        val = int(data["shelf_life_days"])
        if val < 1:
            return error_response("VALIDATION_ERROR", "shelf_life_days must be >= 1.", 400)
        item.shelf_life_days = val
    if "delivery_gap_days" in data:
        val = int(data["delivery_gap_days"])
        if val < 1:
            return error_response("VALIDATION_ERROR", "delivery_gap_days must be >= 1.", 400)
        item.delivery_gap_days = val
    if "cost_per_unit" in data:
        val = float(data["cost_per_unit"])
        if val < 0:
            return error_response("VALIDATION_ERROR", "cost_per_unit must be >= 0.", 400)
        item.cost_per_unit = val
    if "is_active" in data:
        item.is_active = bool(data["is_active"])
    if "supplier_id" in data:
        raw_sid = data.get("supplier_id")
        if raw_sid is None or raw_sid == "":
            item.supplier_id = None
        else:
            try:
                sid = int(raw_sid)
            except (TypeError, ValueError):
                return error_response("VALIDATION_ERROR", "Invalid supplier_id.", 400)
            sup = g.db.query(Supplier).filter(Supplier.id == sid, Supplier.restaurant_id == rid).first()
            if not sup:
                return error_response("NOT_FOUND", "Supplier not found in this restaurant.", 404)
            item.supplier_id = sid

    g.db.add(
        AuditLog(
            user_id=g.current_user.id,
            restaurant_id=rid,
            action="item_updated",
            entity="items",
            entity_id=item.id,
            detail_json=json.dumps({"name": item.name, "is_active": item.is_active}),
            at=datetime.now(timezone.utc),
        )
    )
    g.db.commit()
    g.db.refresh(item)
    return jsonify({"item": _serialize_item(item)}), 200
