"""SmartScale IoT device authentication, telemetry, readings, and management routes."""

from __future__ import annotations

from collections import deque
from datetime import date, datetime, timedelta, timezone
from functools import wraps
import hashlib
import json
import secrets
import threading
import time
from zoneinfo import ZoneInfo

from flask import Blueprint, g, jsonify, request
from sqlalchemy.exc import IntegrityError

from backend.auth.access import (
    error_response,
    require_restaurant_access,
    require_role,
)
from backend.config import get_device_offline_minutes, get_public_device_url
from backend.db import SessionLocal
from backend.models import AuditLog, Device, Item, Restaurant, ScaleReading
from backend.routes.alerts import invalidate_operational_caches

devices_bp = Blueprint("devices", __name__)

_DEVICE_RATE_BUCKETS: dict[int, deque[float]] = {}
_DEVICE_RATE_LOCK = threading.Lock()
DEVICE_RATE_LIMIT_MAX = 60
DEVICE_RATE_LIMIT_WINDOW = 60  # seconds
MAX_WEIGHT_G = 10200.0


def build_secrets_snippet(public_url: str, raw_token: str) -> str:
    return (
        "#pragma once\n"
        '#define WIFI_SSID        "your-wifi"\n'
        '#define WIFI_PASS        "your-password"\n'
        f'#define SMARTSTOCK_URL   "{public_url}"\n'
        f'#define DEVICE_TOKEN     "{raw_token}"'
    )


def hash_device_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_device_token() -> str:
    return f"ss_dev_{secrets.token_urlsafe(24)}"


def _to_utc_aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _iso_utc(dt: datetime | None) -> str | None:
    aware = _to_utc_aware(dt)
    return aware.isoformat().replace("+00:00", "Z") if aware else None


def _is_device_online(last_seen_at: datetime | None, now: datetime | None = None) -> bool:
    seen = _to_utc_aware(last_seen_at)
    if not seen:
        return False
    ref = _to_utc_aware(now) or datetime.now(timezone.utc)
    return (ref - seen).total_seconds() <= get_device_offline_minutes() * 60


def serialize_device(dev: Device, now: datetime | None = None) -> dict:
    return {
        "id": dev.id,
        "restaurant_id": dev.restaurant_id,
        "device_code": dev.device_code,
        "name": dev.name,
        "is_active": dev.is_active,
        "online": bool(dev.is_active and _is_device_online(dev.last_seen_at, now)),
        "last_seen_at": _iso_utc(dev.last_seen_at),
        "fw_version": dev.fw_version,
        "rssi": dev.rssi,
        "ip": dev.ip,
        "queued_count": int(dev.queued_count or 0),
        "created_at": _iso_utc(dev.created_at),
    }


def serialize_scale_reading(
    r: ScaleReading,
    *,
    device_code: str | None = None,
    item_name: str | None = None,
    unit: str | None = None,
) -> dict:
    return {
        "id": r.id,
        "restaurant_id": r.restaurant_id,
        "device_id": r.device_id,
        "device_code": device_code,
        "item_id": r.item_id,
        "item_name": item_name,
        "unit": unit,
        "field": r.field,
        "weight_g": round(float(r.weight_g), 2),
        "weight_kg": round(float(r.weight_kg), 2),
        "stable": bool(r.stable),
        "client_reading_id": r.client_reading_id,
        "measured_at": _iso_utc(r.measured_at),
        "received_at": _iso_utc(r.received_at),
        "entry_date": r.entry_date.isoformat(),
        "status": r.status,
        "used_entry_id": r.used_entry_id,
        "used_by": r.used_by,
        "used_at": _iso_utc(r.used_at),
    }


def _check_device_rate_limit(device_id: int) -> bool:
    now = time.monotonic()
    cutoff = now - DEVICE_RATE_LIMIT_WINDOW
    with _DEVICE_RATE_LOCK:
        dq = _DEVICE_RATE_BUCKETS.get(device_id)
        if dq is None:
            dq = deque()
            _DEVICE_RATE_BUCKETS[device_id] = dq
        while dq and dq[0] <= cutoff:
            dq.popleft()
        if len(dq) >= DEVICE_RATE_LIMIT_MAX:
            return False
        dq.append(now)
        return True


def require_device_auth(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        raw_token = (request.headers.get("X-Device-Token") or "").strip()
        if not raw_token:
            return error_response("UNAUTHORIZED", "Missing X-Device-Token header.", 401)
        tok_hash = hash_device_token(raw_token)
        db = SessionLocal()
        dev = db.query(Device).filter(Device.token_hash == tok_hash, Device.is_active.is_(True)).first()
        if not dev:
            return error_response("UNAUTHORIZED", "Invalid or revoked device token.", 401)
        rest = db.query(Restaurant).filter(Restaurant.id == dev.restaurant_id).first()
        if not rest:
            return error_response("UNAUTHORIZED", "Device restaurant not found.", 401)
        if not _check_device_rate_limit(dev.id):
            return error_response("RATE_LIMITED", "Device rate limit exceeded (60 requests/min).", 429)

        g.db = db
        g.device = dev
        g.device_restaurant = rest
        return fn(*args, **kwargs)

    return wrapper


def _parse_measured_at(raw_val, received_at: datetime) -> datetime | None:
    if raw_val is None or raw_val == "" or raw_val == 0 or raw_val == "0":
        return None
    parsed: datetime | None = None
    if isinstance(raw_val, (int, float)) or (isinstance(raw_val, str) and raw_val.strip().isdigit()):
        try:
            num = float(raw_val)
            if num <= 0:
                return None
            if num > 1e12:
                num /= 1000.0
            parsed = datetime.fromtimestamp(num, tz=timezone.utc)
        except Exception:
            return None
    elif isinstance(raw_val, str):
        s = raw_val.strip()
        try:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
            parsed = dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    if parsed is None:
        return None
    if parsed < received_at - timedelta(hours=36) or parsed > received_at + timedelta(minutes=2):
        return None
    return parsed


def _local_date(dt: datetime, tz_name: str) -> date:
    aware = _to_utc_aware(dt) or datetime.now(timezone.utc)
    try:
        return aware.astimezone(ZoneInfo(tz_name)).date()
    except Exception:
        return aware.date()


def _ingest_one_reading(db, dev: Device, rest: Restaurant, row: dict, received_at: datetime) -> tuple[dict | None, bool, str | None]:
    if not isinstance(row, dict):
        return None, False, "Reading must be a JSON object."

    client_reading_id = str(row.get("client_reading_id") or "").strip()[:128]
    if not client_reading_id:
        return None, False, "client_reading_id is required."

    existing = (
        db.query(ScaleReading)
        .filter(ScaleReading.device_id == dev.id, ScaleReading.client_reading_id == client_reading_id)
        .first()
    )
    if existing:
        ex_item = db.query(Item).filter(Item.id == existing.item_id).first()
        return (
            serialize_scale_reading(
                existing,
                device_code=dev.device_code,
                item_name=ex_item.name if ex_item else None,
                unit=ex_item.unit if ex_item else "kg",
            ),
            True,
            None,
        )

    if getattr(rest, "entry_mode", "manual") != "sensor":
        return None, False, "Restaurant entry_mode must be 'sensor' to accept scale readings."

    try:
        item_id = int(row.get("item_id"))
    except (TypeError, ValueError):
        return None, False, "Valid item_id is required."

    item = (
        db.query(Item)
        .filter(Item.id == item_id, Item.restaurant_id == rest.id, Item.is_active.is_(True))
        .first()
    )
    if not item:
        return None, False, f"Active item {item_id} not found in this restaurant."
    if item.unit != "kg":
        return None, False, f"Item '{item.name}' has unit '{item.unit}'; only kg items use the scale."

    field = str(row.get("field") or "").strip().lower()
    if field not in ("opening", "closing"):
        return None, False, "field must be 'opening' or 'closing'."

    if row.get("stable") is not True:
        return None, False, "Reading must be stable before submission."

    try:
        weight_g = float(row.get("weight_g"))
    except (TypeError, ValueError):
        return None, False, "weight_g must be numeric."
    if not (0.0 < weight_g <= MAX_WEIGHT_G):
        return None, False, f"weight_g must be > 0 and <= {int(MAX_WEIGHT_G)}."

    weight_kg = round(weight_g / 1000.0, 2)
    measured_dt = _parse_measured_at(row.get("measured_at"), received_at)
    effective_dt = measured_dt or received_at
    entry_date = _local_date(effective_dt, rest.timezone)

    reading = ScaleReading(
        restaurant_id=rest.id,
        device_id=dev.id,
        item_id=item.id,
        field=field,
        weight_g=round(weight_g, 2),
        weight_kg=weight_kg,
        stable=True,
        client_reading_id=client_reading_id,
        measured_at=measured_dt,
        received_at=received_at,
        entry_date=entry_date,
        status="pending",
    )
    db.add(reading)
    db.flush()
    db.add(
        AuditLog(
            user_id=None,
            restaurant_id=rest.id,
            action="scale_reading_received",
            entity="scale_readings",
            entity_id=reading.id,
            detail_json=json.dumps(
                {
                    "device_code": dev.device_code,
                    "item_id": item.id,
                    "item_name": item.name,
                    "field": field,
                    "weight_kg": weight_kg,
                    "entry_date": entry_date.isoformat(),
                    "client_reading_id": client_reading_id,
                }
            ),
            at=received_at,
        )
    )
    invalidate_operational_caches(db, rest.id)
    return (
        serialize_scale_reading(
            reading,
            device_code=dev.device_code,
            item_name=item.name,
            unit=item.unit,
        ),
        False,
        None,
    )


# ---------------------------------------------------------------------------
# Device IoT Endpoints (X-Device-Token)
# ---------------------------------------------------------------------------


@devices_bp.get("/api/iot/config")
@require_device_auth
def iot_config():
    rest = g.device_restaurant
    kg_items = (
        g.db.query(Item)
        .filter(Item.restaurant_id == rest.id, Item.is_active.is_(True), Item.unit == "kg")
        .order_by(Item.id.asc())
        .all()
    )
    return (
        jsonify(
            {
                "device_code": g.device.device_code,
                "restaurant": {
                    "id": rest.id,
                    "name": rest.name,
                    "timezone": rest.timezone,
                    "entry_mode": getattr(rest, "entry_mode", "manual"),
                },
                "items": [{"id": it.id, "name": it.name} for it in kg_items],
                "server_time": _iso_utc(datetime.now(timezone.utc)),
            }
        ),
        200,
    )


@devices_bp.post("/api/iot/heartbeat")
@require_device_auth
def iot_heartbeat():
    data = request.get_json(silent=True) or {}
    now = datetime.now(timezone.utc)
    dev = g.device
    dev.last_seen_at = now
    if "fw_version" in data and data["fw_version"] is not None:
        dev.fw_version = str(data["fw_version"])[:64]
    if "rssi" in data and data["rssi"] is not None:
        try:
            dev.rssi = int(data["rssi"])
        except (TypeError, ValueError):
            pass
    if "ip" in data and data["ip"] is not None:
        dev.ip = str(data["ip"])[:64]
    if "queued_count" in data and data["queued_count"] is not None:
        try:
            dev.queued_count = max(0, int(data["queued_count"]))
        except (TypeError, ValueError):
            pass
    invalidate_operational_caches(g.db, g.device_restaurant.id)
    g.db.commit()
    return jsonify({"server_time": _iso_utc(now)}), 200


@devices_bp.post("/api/iot/readings")
@require_device_auth
def iot_post_reading():
    data = request.get_json(silent=True) or {}
    now = datetime.now(timezone.utc)
    dev = g.device
    rest = g.device_restaurant
    dev.last_seen_at = now

    reading_dict, is_dup, err_msg = _ingest_one_reading(g.db, dev, rest, data, now)
    if err_msg:
        g.db.rollback()
        return error_response("VALIDATION_ERROR", err_msg, 400)
    g.db.commit()
    if is_dup:
        return jsonify({"reading": reading_dict, "duplicate": True}), 200
    return jsonify({"reading": reading_dict}), 201


@devices_bp.post("/api/iot/readings/batch")
@require_device_auth
def iot_post_readings_batch():
    data = request.get_json(silent=True) or {}
    rows = data.get("readings")
    if not isinstance(rows, list):
        return error_response("VALIDATION_ERROR", "'readings' must be a list.", 400)
    if len(rows) > 50:
        return error_response("VALIDATION_ERROR", "Maximum 50 readings allowed per batch.", 400)

    now = datetime.now(timezone.utc)
    dev = g.device
    rest = g.device_restaurant
    dev.last_seen_at = now

    results = []
    for idx, row in enumerate(rows):
        cid = str(row.get("client_reading_id") or "").strip()[:128] if isinstance(row, dict) else ""
        sp = g.db.begin_nested()
        try:
            reading_dict, is_dup, err_msg = _ingest_one_reading(g.db, dev, rest, row, now)
        except IntegrityError:
            sp.rollback()
            reading_dict, is_dup, err_msg = _ingest_one_reading(g.db, dev, rest, row, now)

        if err_msg:
            sp.rollback()
            results.append(
                {"index": idx, "client_reading_id": cid or None, "status": "error", "error": err_msg}
            )
        else:
            sp.commit()
            results.append(
                {
                    "index": idx,
                    "client_reading_id": reading_dict["client_reading_id"],
                    "status": "duplicate" if is_dup else "created",
                    "duplicate": is_dup,
                    "reading": reading_dict,
                }
            )

    g.db.commit()
    return jsonify({"results": results}), 200


# ---------------------------------------------------------------------------
# Restaurant Owner / Manager / Staff Endpoints (JWT Auth)
# ---------------------------------------------------------------------------


@devices_bp.get("/api/restaurants/<int:rid>/devices")
@require_role("owner", "manager")
@require_restaurant_access("rid")
def list_devices(rid: int):
    devs = (
        g.db.query(Device)
        .filter(Device.restaurant_id == rid)
        .order_by(Device.id.asc())
        .all()
    )
    now = datetime.now(timezone.utc)
    return (
        jsonify(
            {
                "devices": [serialize_device(d, now) for d in devs],
                "public_device_url": get_public_device_url(),
                "offline_minutes": get_device_offline_minutes(),
            }
        ),
        200,
    )


@devices_bp.post("/api/restaurants/<int:rid>/devices")
@require_role("owner")
@require_restaurant_access("rid")
def create_device(rid: int):
    if getattr(g.restaurant, "entry_mode", "manual") != "sensor":
        return error_response(
            "VALIDATION_ERROR",
            "Switch restaurant entry mode to 'sensor' before registering a scale.",
            400,
        )
    data = request.get_json(silent=True) or {}
    code = (data.get("device_code") or "").strip().upper()[:64]
    name = (data.get("name") or "").strip()[:120]
    if not code or not name:
        return error_response("VALIDATION_ERROR", "device_code and name are required.", 400)

    existing = (
        g.db.query(Device)
        .filter(Device.restaurant_id == rid, Device.device_code == code)
        .first()
    )
    if existing:
        return error_response("CONFLICT", f"Device code '{code}' already exists in this restaurant.", 409)

    raw_token = generate_device_token()
    now = datetime.now(timezone.utc)
    dev = Device(
        restaurant_id=rid,
        device_code=code,
        name=name,
        token_hash=hash_device_token(raw_token),
        is_active=True,
        created_by=g.current_user.id,
        created_at=now,
    )
    g.db.add(dev)
    g.db.flush()
    g.db.add(
        AuditLog(
            user_id=g.current_user.id,
            restaurant_id=rid,
            action="device_created",
            entity="devices",
            entity_id=dev.id,
            detail_json=json.dumps({"device_code": dev.device_code, "name": dev.name}),
            at=now,
        )
    )
    invalidate_operational_caches(g.db, rid)
    g.db.commit()
    g.db.refresh(dev)
    public_url = get_public_device_url()
    return (
        jsonify(
            {
                "device": serialize_device(dev, now),
                "token": raw_token,
                "public_device_url": public_url,
                "secrets_h": build_secrets_snippet(public_url, raw_token),
            }
        ),
        201,
    )


@devices_bp.patch("/api/restaurants/<int:rid>/devices/<int:did>")
@require_role("owner")
@require_restaurant_access("rid")
def patch_device(rid: int, did: int):
    dev = g.db.query(Device).filter(Device.id == did, Device.restaurant_id == rid).first()
    if not dev:
        return error_response("NOT_FOUND", "Device not found.", 404)

    data = request.get_json(silent=True) or {}
    changes = {}
    if "name" in data:
        new_name = (data.get("name") or "").strip()[:120]
        if not new_name:
            return error_response("VALIDATION_ERROR", "Device name cannot be empty.", 400)
        dev.name = new_name
        changes["name"] = new_name
    if "is_active" in data:
        dev.is_active = bool(data["is_active"])
        changes["is_active"] = dev.is_active

    now = datetime.now(timezone.utc)
    g.db.add(
        AuditLog(
            user_id=g.current_user.id,
            restaurant_id=rid,
            action="device_updated",
            entity="devices",
            entity_id=dev.id,
            detail_json=json.dumps({"device_code": dev.device_code, **changes}),
            at=now,
        )
    )
    invalidate_operational_caches(g.db, rid)
    g.db.commit()
    g.db.refresh(dev)
    return jsonify({"device": serialize_device(dev, now)}), 200


@devices_bp.post("/api/restaurants/<int:rid>/devices/<int:did>/rotate-token")
@require_role("owner")
@require_restaurant_access("rid")
def rotate_device_token(rid: int, did: int):
    dev = g.db.query(Device).filter(Device.id == did, Device.restaurant_id == rid).first()
    if not dev:
        return error_response("NOT_FOUND", "Device not found.", 404)

    raw_token = generate_device_token()
    dev.token_hash = hash_device_token(raw_token)
    dev.is_active = True
    now = datetime.now(timezone.utc)
    g.db.add(
        AuditLog(
            user_id=g.current_user.id,
            restaurant_id=rid,
            action="device_token_rotated",
            entity="devices",
            entity_id=dev.id,
            detail_json=json.dumps({"device_code": dev.device_code}),
            at=now,
        )
    )
    invalidate_operational_caches(g.db, rid)
    g.db.commit()
    g.db.refresh(dev)
    public_url = get_public_device_url()
    return (
        jsonify(
            {
                "device": serialize_device(dev, now),
                "token": raw_token,
                "public_device_url": public_url,
                "secrets_h": build_secrets_snippet(public_url, raw_token),
            }
        ),
        200,
    )


@devices_bp.get("/api/restaurants/<int:rid>/scale-readings")
@require_role("owner", "manager", "staff")
@require_restaurant_access("rid")
def list_scale_readings(rid: int):
    q = (
        g.db.query(ScaleReading, Device.device_code, Item.name, Item.unit)
        .join(Device, Device.id == ScaleReading.device_id)
        .join(Item, Item.id == ScaleReading.item_id)
        .filter(ScaleReading.restaurant_id == rid)
    )
    date_str = request.args.get("date")
    if date_str:
        try:
            target_date = date.fromisoformat(date_str.strip())
        except ValueError:
            return error_response("VALIDATION_ERROR", "Invalid 'date' parameter (YYYY-MM-DD).", 400)
        q = q.filter(ScaleReading.entry_date == target_date)
    else:
        q = q.filter(ScaleReading.entry_date == _local_date(datetime.now(timezone.utc), g.restaurant.timezone))

    status_filter = (request.args.get("status") or "").strip().lower()
    if status_filter:
        if status_filter not in ("pending", "used", "dismissed"):
            return error_response("VALIDATION_ERROR", "Invalid 'status' filter.", 400)
        q = q.filter(ScaleReading.status == status_filter)

    rows = q.order_by(ScaleReading.received_at.desc(), ScaleReading.id.desc()).limit(200).all()
    return (
        jsonify(
            {
                "readings": [
                    serialize_scale_reading(r, device_code=dc, item_name=iname, unit=unit)
                    for r, dc, iname, unit in rows
                ]
            }
        ),
        200,
    )


@devices_bp.post("/api/restaurants/<int:rid>/scale-readings/<int:reading_id>/dismiss")
@require_role("owner", "manager", "staff")
@require_restaurant_access("rid")
def dismiss_scale_reading(rid: int, reading_id: int):
    reading = (
        g.db.query(ScaleReading)
        .filter(ScaleReading.id == reading_id, ScaleReading.restaurant_id == rid)
        .first()
    )
    if not reading:
        return error_response("NOT_FOUND", "Scale reading not found.", 404)
    if reading.status == "used":
        return error_response("CONFLICT", "Cannot dismiss a reading that is already used.", 409)

    reading.status = "dismissed"
    invalidate_operational_caches(g.db, rid)
    g.db.commit()
    dev = g.db.query(Device).filter(Device.id == reading.device_id).first()
    it = g.db.query(Item).filter(Item.id == reading.item_id).first()
    return (
        jsonify(
            {
                "reading": serialize_scale_reading(
                    reading,
                    device_code=dev.device_code if dev else None,
                    item_name=it.name if it else None,
                    unit=it.unit if it else None,
                )
            }
        ),
        200,
    )
