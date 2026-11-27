"""JWT creation and decoding helpers using PyJWT."""

from datetime import datetime, timedelta, timezone
import jwt

from backend.config import Config


def create_access_token(user_id: int, role: str, secret: str | None = None, expires_hours: int | None = None) -> str:
    """Create a signed HS256 JWT for an authenticated user."""
    now = datetime.now(timezone.utc)
    hours = expires_hours if expires_hours is not None else Config.JWT_EXPIRES_HOURS
    payload = {
        "sub": str(user_id),
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=hours)).timestamp()),
    }
    return jwt.encode(payload, secret or Config.JWT_SECRET, algorithm="HS256")


def decode_access_token(token: str, secret: str | None = None) -> dict:
    """Decode and validate an HS256 JWT token."""
    return jwt.decode(token, secret or Config.JWT_SECRET, algorithms=["HS256"])
