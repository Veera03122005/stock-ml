"""Auth and profile routes: /api/auth/register, /api/auth/login, /api/me."""

from collections import deque
import re
import threading
import time
from flask import Blueprint, g, jsonify, request

from backend.auth.access import (
    error_response,
    get_accessible_restaurants,
    require_auth,
    serialize_restaurant,
)
from backend.auth.jwt import create_access_token
from backend.auth.passwords import hash_password, verify_password
from backend.config import is_production_env, min_password_length
from backend.db import SessionLocal
from backend.models import User

auth_bp = Blueprint("auth", __name__)

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

_LOGIN_ATTEMPTS: dict[tuple[str, str], deque[float]] = {}
_LOGIN_LOCK = threading.Lock()
LOGIN_RATE_LIMIT_MAX = 10
LOGIN_RATE_LIMIT_WINDOW = 900  # 15 minutes


def _client_ip() -> str:
    forwarded = (request.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
    return forwarded or (request.remote_addr or "unknown")


def _check_and_record_login_attempt(email: str) -> bool:
    """Return True if request is within limit, False if rate-limited (production only)."""
    if not is_production_env():
        return True
    key = (_client_ip(), email)
    now = time.monotonic()
    cutoff = now - LOGIN_RATE_LIMIT_WINDOW
    with _LOGIN_LOCK:
        dq = _LOGIN_ATTEMPTS.get(key)
        if dq is None:
            dq = deque()
            _LOGIN_ATTEMPTS[key] = dq
        while dq and dq[0] <= cutoff:
            dq.popleft()
        if len(dq) >= LOGIN_RATE_LIMIT_MAX:
            return False
        dq.append(now)
        return True


def _serialize_user(user: User) -> dict:
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "role": user.role,
        "is_active": user.is_active,
    }


@auth_bp.post("/api/auth/register")
def register():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    min_len = min_password_length()
    if not name or not email or not _EMAIL_RE.match(email) or len(password) < min_len:
        return error_response(
            "VALIDATION_ERROR",
            f"Valid name, email, and password (min {min_len} characters) are required.",
            400,
        )

    db = SessionLocal()
    existing = db.query(User).filter(User.email == email).first()
    if existing:
        return error_response("CONFLICT", "Email is already registered.", 409)

    user = User(
        name=name,
        email=email,
        password_hash=hash_password(password),
        role="owner",
        created_by=None,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id, user.role)
    return (
        jsonify(
            {
                "token": token,
                "user": _serialize_user(user),
                "restaurants": [],
            }
        ),
        201,
    )


@auth_bp.post("/api/auth/login")
def login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not email or not password:
        return error_response("VALIDATION_ERROR", "Email and password are required.", 400)

    if not _check_and_record_login_attempt(email):
        return error_response(
            "RATE_LIMITED",
            "Too many login attempts. Please wait 15 minutes and try again.",
            429,
        )

    db = SessionLocal()
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(password, user.password_hash):
        return error_response("UNAUTHORIZED", "Invalid email or password.", 401)
    if not user.is_active:
        return error_response("FORBIDDEN", "Account is deactivated.", 403)

    restaurants = [serialize_restaurant(r) for r in get_accessible_restaurants(db, user)]
    token = create_access_token(user.id, user.role)
    return (
        jsonify(
            {
                "token": token,
                "user": _serialize_user(user),
                "restaurants": restaurants,
            }
        ),
        200,
    )


@auth_bp.get("/api/me")
@require_auth
def get_me():
    restaurants = [
        serialize_restaurant(r) for r in get_accessible_restaurants(g.db, g.current_user)
    ]
    return (
        jsonify(
            {
                "user": _serialize_user(g.current_user),
                "restaurants": restaurants,
            }
        ),
        200,
    )


@auth_bp.patch("/api/me")
@require_auth
def update_me():
    data = request.get_json(silent=True) or {}
    user = g.current_user
    db = g.db

    if "name" in data:
        new_name = (data.get("name") or "").strip()
        if not new_name:
            return error_response("VALIDATION_ERROR", "Name cannot be empty.", 400)
        user.name = new_name

    if "new_password" in data and data.get("new_password") is not None:
        current_pw = data.get("current_password") or ""
        new_pw = data.get("new_password") or ""
        if not verify_password(current_pw, user.password_hash):
            return error_response("VALIDATION_ERROR", "Current password is incorrect.", 400)
        min_len = min_password_length()
        if len(new_pw) < min_len:
            return error_response(
                "VALIDATION_ERROR", f"New password must be at least {min_len} characters.", 400
            )
        user.password_hash = hash_password(new_pw)

    db.commit()
    db.refresh(user)
    return jsonify({"user": _serialize_user(user)}), 200
