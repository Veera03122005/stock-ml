"""RBAC, restaurant isolation, cost redaction, and standard error helpers."""

from copy import deepcopy
from functools import wraps
from typing import Any

import jwt
from flask import g, jsonify, request

from backend.auth.jwt import decode_access_token
from backend.db import SessionLocal
from backend.models import Restaurant, RestaurantMember, User

COST_KEYS = frozenset(
    {
        "cost_per_unit",
        "order_value",
        "total_order_value",
        "food_cost",
        "waste_cost",
        "total_cost",
        "cost_impact",
    }
)


def error_response(
    code: str,
    message: str,
    status: int,
    details: dict[str, Any] | None = None,
):
    """Return a JSON error matching docs/API_CONTRACT.md."""
    return (
        jsonify(
            {
                "error": {
                    "code": code,
                    "message": message,
                    "details": details or {},
                }
            }
        ),
        status,
    )


def redact_costs(payload: Any, role: str) -> Any:
    """Recursively omit cost/value keys when viewer role is not 'owner'."""
    if role == "owner":
        return payload

    def _strip(obj: Any) -> Any:
        if isinstance(obj, dict):
            return {k: _strip(v) for k, v in obj.items() if k not in COST_KEYS}
        if isinstance(obj, list):
            return [_strip(item) for item in obj]
        return obj

    return _strip(deepcopy(payload))


def serialize_restaurant(restaurant: Restaurant) -> dict[str, Any]:
    """Serialize Restaurant ORM row to API JSON."""
    created_at = restaurant.created_at.isoformat().replace("+00:00", "Z") if restaurant.created_at else None
    return {
        "id": restaurant.id,
        "owner_id": restaurant.owner_id,
        "name": restaurant.name,
        "city": restaurant.city,
        "country_code": restaurant.country_code,
        "lat": restaurant.lat,
        "lon": restaurant.lon,
        "timezone": restaurant.timezone,
        "entry_mode": getattr(restaurant, "entry_mode", "manual"),
        "created_at": created_at,
    }


def get_accessible_restaurants(db, user: User) -> list[Restaurant]:
    """Return restaurants the user can access (all owned for owner; 1 assigned for member)."""
    if user.role == "owner":
        return (
            db.query(Restaurant)
            .filter(Restaurant.owner_id == user.id)
            .order_by(Restaurant.id.asc())
            .all()
        )
    membership = (
        db.query(RestaurantMember)
        .filter(RestaurantMember.user_id == user.id)
        .first()
    )
    if not membership:
        return []
    restaurant = db.query(Restaurant).filter(Restaurant.id == membership.restaurant_id).first()
    return [restaurant] if restaurant else []


def require_auth(fn):
    """Authenticate Bearer JWT, verify active user, attach g.current_user."""

    @wraps(fn)
    def wrapper(*args, **kwargs):
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return error_response("UNAUTHORIZED", "Missing or invalid Authorization header.", 401)
        token = auth_header[len("Bearer ") :].strip()
        if not token:
            return error_response("UNAUTHORIZED", "Missing Bearer token.", 401)

        try:
            claims = decode_access_token(token)
            user_id = int(claims["sub"])
        except (jwt.PyJWTError, KeyError, ValueError):
            return error_response("UNAUTHORIZED", "Invalid or expired token.", 401)

        db = SessionLocal()
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            return error_response("UNAUTHORIZED", "User account not found.", 401)
        if not user.is_active:
            return error_response("FORBIDDEN", "Account is deactivated.", 403)

        g.db = db
        g.current_user = user
        g.current_membership = (
            db.query(RestaurantMember)
            .filter(RestaurantMember.user_id == user.id)
            .first()
            if user.role in ("manager", "staff")
            else None
        )
        return fn(*args, **kwargs)

    return wrapper


def require_role(*allowed_roles: str):
    """Require authenticated user's role to be in allowed_roles."""

    def decorator(fn):
        @wraps(fn)
        @require_auth
        def wrapper(*args, **kwargs):
            if g.current_user.role not in allowed_roles:
                return error_response(
                    "FORBIDDEN",
                    "You do not have permission to perform this action.",
                    403,
                )
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def require_restaurant_access(param_name: str = "rid"):
    """Verify current_user can access restaurant {rid}; attach g.restaurant."""

    def decorator(fn):
        @wraps(fn)
        @require_auth
        def wrapper(*args, **kwargs):
            rid = kwargs.get(param_name)
            if rid is None:
                return error_response("BAD_REQUEST", "Restaurant ID is required.", 400)
            db = g.db
            restaurant = db.query(Restaurant).filter(Restaurant.id == rid).first()
            if not restaurant:
                return error_response("NOT_FOUND", "Restaurant not found.", 404)

            user = g.current_user
            if user.role == "owner":
                if restaurant.owner_id != user.id:
                    return error_response(
                        "FORBIDDEN",
                        "You do not have access to this restaurant.",
                        403,
                    )
            else:
                membership = g.current_membership
                if not membership or membership.restaurant_id != restaurant.id:
                    return error_response(
                        "FORBIDDEN",
                        "You do not have access to this restaurant.",
                        403,
                    )

            g.restaurant = restaurant
            return fn(*args, **kwargs)

        return wrapper

    return decorator
