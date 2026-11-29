"""Restaurant CRUD and geocode routes."""

from datetime import datetime, timezone
import json
import requests
from flask import Blueprint, g, jsonify, request

from backend.auth.access import (
    error_response,
    require_restaurant_access,
    require_role,
    serialize_restaurant,
)
from backend.models import AuditLog, ExternalCache, Restaurant

restaurants_bp = Blueprint("restaurants", __name__)

OPEN_METEO_GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"


def _log_audit(db, user_id: int, restaurant_id: int, action: str, entity: str, entity_id: int, detail: dict):
    db.add(
        AuditLog(
            user_id=user_id,
            restaurant_id=restaurant_id,
            action=action,
            entity=entity,
            entity_id=entity_id,
            detail_json=json.dumps(detail),
            at=datetime.now(timezone.utc),
        )
    )


def lookup_geocode(db, city: str, country_code: str | None = None) -> list[dict]:
    """Geocode a city using Agent A's module if present, else cached Open-Meteo lookup."""
    try:
        from backend.external.geocode import geocode_city as external_geocode  # type: ignore

        return external_geocode(city=city, country_code=country_code, db=db)
    except ImportError:
        pass

    cc_norm = (country_code or "").strip().upper()
    cache_key = f"geocode:{city.strip().lower()}:{cc_norm}"
    cached = db.query(ExternalCache).filter(ExternalCache.key == cache_key).first()
    if cached:
        return json.loads(cached.payload_json)

    params = {"name": city.strip(), "count": 5, "language": "en", "format": "json"}
    try:
        resp = requests.get(OPEN_METEO_GEOCODE_URL, params=params, timeout=10)
        resp.raise_for_status()
        raw_results = resp.json().get("results") or []
    except Exception:
        return []

    formatted = []
    for item in raw_results:
        item_cc = (item.get("country_code") or "").upper()
        if cc_norm and item_cc != cc_norm:
            continue
        formatted.append(
            {
                "name": item.get("name") or city.strip(),
                "country_code": item_cc or "IN",
                "admin1": item.get("admin1") or "",
                "lat": float(item["latitude"]),
                "lon": float(item["longitude"]),
                "timezone": item.get("timezone") or "UTC",
            }
        )

    if not formatted and cc_norm:
        # Retry unfiltered if country filter matched nothing
        for item in raw_results:
            formatted.append(
                {
                    "name": item.get("name") or city.strip(),
                    "country_code": (item.get("country_code") or "IN").upper(),
                    "admin1": item.get("admin1") or "",
                    "lat": float(item["latitude"]),
                    "lon": float(item["longitude"]),
                    "timezone": item.get("timezone") or "UTC",
                }
            )

    if formatted:
        db.merge(
            ExternalCache(
                key=cache_key,
                payload_json=json.dumps(formatted),
                fetched_at=datetime.now(timezone.utc),
            )
        )
        db.commit()
    return formatted


@restaurants_bp.get("/api/geocode")
@require_role("owner")
def geocode_city():
    city = (request.args.get("city") or "").strip()
    country_code = (request.args.get("country_code") or "").strip() or None
    if not city:
        return error_response("VALIDATION_ERROR", "Query parameter 'city' is required.", 400)
    results = lookup_geocode(g.db, city, country_code)
    return jsonify({"results": results}), 200


@restaurants_bp.get("/api/restaurants")
@require_role("owner")
def list_restaurants():
    rows = (
        g.db.query(Restaurant)
        .filter(Restaurant.owner_id == g.current_user.id)
        .order_by(Restaurant.id.asc())
        .all()
    )
    return jsonify({"restaurants": [serialize_restaurant(r) for r in rows]}), 200


@restaurants_bp.post("/api/restaurants")
@require_role("owner")
def create_restaurant():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    city = (data.get("city") or "").strip()
    entry_mode = (data.get("entry_mode") or "manual").strip().lower()
    if not name or not city:
        return error_response("VALIDATION_ERROR", "Name and city are required.", 400)
    if entry_mode not in ("manual", "sensor"):
        return error_response("VALIDATION_ERROR", "entry_mode must be 'manual' or 'sensor'.", 400)

    has_coords = (
        data.get("lat") is not None
        and data.get("lon") is not None
        and bool((data.get("timezone") or "").strip())
    )
    if has_coords:
        lat = float(data["lat"])
        lon = float(data["lon"])
        tz = data["timezone"].strip()
        cc = (data.get("country_code") or "IN").strip().upper()
    else:
        cc_hint = (data.get("country_code") or "").strip().upper() or None
        matches = lookup_geocode(g.db, city, cc_hint)
        if not matches:
            return error_response(
                "GEOCODE_NOT_FOUND",
                f"Could not geocode city '{city}'. Please select or provide coordinates.",
                400,
            )
        if data.get("disambiguate") and len(matches) > 1:
            return error_response(
                "MULTIPLE_LOCATIONS",
                "Multiple matching cities found; pick one.",
                409,
                {"candidates": matches},
            )
        top = matches[0]
        lat = float(top["lat"])
        lon = float(top["lon"])
        tz = str(top["timezone"])
        cc = str(top["country_code"]).upper()

    restaurant = Restaurant(
        owner_id=g.current_user.id,
        name=name,
        city=city,
        country_code=cc,
        lat=lat,
        lon=lon,
        timezone=tz,
        entry_mode=entry_mode,
    )
    g.db.add(restaurant)
    g.db.flush()
    _log_audit(
        g.db,
        g.current_user.id,
        restaurant.id,
        "restaurant_created",
        "restaurants",
        restaurant.id,
        {"name": restaurant.name, "city": restaurant.city, "country_code": restaurant.country_code},
    )
    g.db.commit()
    g.db.refresh(restaurant)
    return jsonify({"restaurant": serialize_restaurant(restaurant)}), 201


@restaurants_bp.get("/api/restaurants/<int:rid>")
@require_role("owner", "manager")
@require_restaurant_access("rid")
def get_restaurant(rid: int):
    return jsonify({"restaurant": serialize_restaurant(g.restaurant)}), 200


@restaurants_bp.route("/api/restaurants/<int:rid>", methods=["PUT", "PATCH"])
@require_role("owner")
@require_restaurant_access("rid")
def update_restaurant(rid: int):
    data = request.get_json(silent=True) or {}
    r = g.restaurant
    if "name" in data:
        if not (data["name"] or "").strip():
            return error_response("VALIDATION_ERROR", "Restaurant name cannot be empty.", 400)
        r.name = data["name"].strip()
    if "city" in data:
        if not (data["city"] or "").strip():
            return error_response("VALIDATION_ERROR", "City cannot be empty.", 400)
        r.city = data["city"].strip()
    if "country_code" in data and (data["country_code"] or "").strip():
        r.country_code = data["country_code"].strip().upper()
    if "lat" in data:
        r.lat = float(data["lat"])
    if "lon" in data:
        r.lon = float(data["lon"])
    if "timezone" in data and (data["timezone"] or "").strip():
        r.timezone = data["timezone"].strip()
    if "entry_mode" in data:
        mode = str(data["entry_mode"] or "").strip().lower()
        if mode not in ("manual", "sensor"):
            return error_response("VALIDATION_ERROR", "entry_mode must be 'manual' or 'sensor'.", 400)
        r.entry_mode = mode

    _log_audit(
        g.db,
        g.current_user.id,
        r.id,
        "restaurant_updated",
        "restaurants",
        r.id,
        {"name": r.name, "city": r.city, "entry_mode": r.entry_mode},
    )
    g.db.commit()
    g.db.refresh(r)
    return jsonify({"restaurant": serialize_restaurant(r)}), 200
