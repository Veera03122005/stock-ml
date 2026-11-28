"""User and restaurant member management routes."""

from datetime import datetime, timezone
import json
import re
from flask import Blueprint, g, jsonify, request

from backend.auth.access import (
    error_response,
    require_auth,
    require_restaurant_access,
    require_role,
)
from backend.auth.passwords import hash_password
from backend.config import min_password_length
from backend.models import AuditLog, Restaurant, RestaurantMember, User

users_bp = Blueprint("users", __name__)
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _serialize_member_user(user: User, restaurant_id: int) -> dict:
    created_at = user.created_at.isoformat().replace("+00:00", "Z") if user.created_at else None
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "role": user.role,
        "restaurant_id": restaurant_id,
        "is_active": user.is_active,
        "created_at": created_at,
    }


@users_bp.get("/api/restaurants/<int:rid>/users")
@require_role("owner", "manager")
@require_restaurant_access("rid")
def list_users(rid: int):
    q = (
        g.db.query(User, RestaurantMember)
        .join(RestaurantMember, RestaurantMember.user_id == User.id)
        .filter(RestaurantMember.restaurant_id == rid)
    )
    if g.current_user.role == "manager":
        q = q.filter(RestaurantMember.role == "staff")
    rows = q.order_by(User.id.asc()).all()
    return jsonify({"users": [_serialize_member_user(u, m.restaurant_id) for u, m in rows]}), 200


@users_bp.post("/api/restaurants/<int:rid>/users")
@require_role("owner", "manager")
@require_restaurant_access("rid")
def create_user(rid: int):
    data = request.get_json(silent=True) or {}
    role = (data.get("role") or "").strip()
    if role not in ("manager", "staff"):
        return error_response("VALIDATION_ERROR", "Role must be 'manager' or 'staff'.", 400)
    if g.current_user.role == "manager" and role != "staff":
        return error_response("FORBIDDEN", "Managers can only create staff accounts.", 403)

    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    min_len = min_password_length()
    if not name or not email or not _EMAIL_RE.match(email) or len(password) < min_len:
        return error_response(
            "VALIDATION_ERROR",
            f"Valid name, email, and password (min {min_len} chars) required.",
            400,
        )

    if g.db.query(User).filter(User.email == email).first():
        return error_response("CONFLICT", "Email is already registered.", 409)

    user = User(
        name=name,
        email=email,
        password_hash=hash_password(password),
        role=role,
        created_by=g.current_user.id,
        is_active=True,
    )
    g.db.add(user)
    g.db.flush()
    membership = RestaurantMember(
        user_id=user.id,
        restaurant_id=rid,
        role=role,
        created_by=g.current_user.id,
    )
    g.db.add(membership)
    g.db.add(
        AuditLog(
            user_id=g.current_user.id,
            restaurant_id=rid,
            action="user_created",
            entity="users",
            entity_id=user.id,
            detail_json=json.dumps({"email": user.email, "role": user.role}),
            at=datetime.now(timezone.utc),
        )
    )
    g.db.commit()
    g.db.refresh(user)
    return jsonify({"user": _serialize_member_user(user, rid)}), 201


@users_bp.patch("/api/users/<int:uid>")
@require_auth
def patch_user(uid: int):
    caller = g.current_user
    if caller.role == "staff":
        return error_response("FORBIDDEN", "Staff cannot manage user accounts.", 403)

    target = g.db.query(User).filter(User.id == uid).first()
    if not target:
        return error_response("NOT_FOUND", "User not found.", 404)

    membership = (
        g.db.query(RestaurantMember)
        .filter(RestaurantMember.user_id == target.id)
        .first()
    )
    if not membership:
        return error_response("FORBIDDEN", "Cannot modify this user.", 403)

    restaurant = g.db.query(Restaurant).filter(Restaurant.id == membership.restaurant_id).first()
    if not restaurant:
        return error_response("NOT_FOUND", "Restaurant not found.", 404)

    if caller.role == "owner":
        if restaurant.owner_id != caller.id:
            return error_response("FORBIDDEN", "You do not have access to this user.", 403)
    elif caller.role == "manager":
        if (
            not g.current_membership
            or g.current_membership.restaurant_id != membership.restaurant_id
            or target.role != "staff"
        ):
            return error_response(
                "FORBIDDEN",
                "Managers can only manage staff in their assigned restaurant.",
                403,
            )

    data = request.get_json(silent=True) or {}
    changes = {}
    if "is_active" in data:
        target.is_active = bool(data["is_active"])
        changes["is_active"] = target.is_active
    if "password" in data and data["password"]:
        min_len = min_password_length()
        if len(data["password"]) < min_len:
            return error_response("VALIDATION_ERROR", f"Password must be at least {min_len} characters.", 400)
        target.password_hash = hash_password(data["password"])
        changes["password_reset"] = True

    g.db.add(
        AuditLog(
            user_id=caller.id,
            restaurant_id=membership.restaurant_id,
            action="user_updated",
            entity="users",
            entity_id=target.id,
            detail_json=json.dumps(changes),
            at=datetime.now(timezone.utc),
        )
    )
    g.db.commit()
    g.db.refresh(target)
    return jsonify({"user": _serialize_member_user(target, membership.restaurant_id)}), 200
