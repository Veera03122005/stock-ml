"""Application configuration loaded from environment variables."""

import os
from pathlib import Path
import socket
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")
APP_VERSION = "1.1.0"


def _normalize_database_url(raw_url: str) -> str:
    """Normalize DATABASE_URL for SQLAlchemy (postgres:// -> postgresql://)."""
    if raw_url.startswith("postgres://"):
        return "postgresql://" + raw_url[len("postgres://") :]
    return raw_url


class Config:
    """Central runtime configuration."""

    SEED: int = int(os.getenv("SEED", "42"))
    FLASK_ENV: str = os.getenv("FLASK_ENV", "development")
    PORT: int = int(os.getenv("PORT", "5000"))

    SECRET_KEY: str = os.getenv("SECRET_KEY", "dev-secret-key-smartstock-change-me-32b")
    JWT_SECRET: str = os.getenv("JWT_SECRET", "dev-jwt-secret-key-smartstock-change-me-32b")
    JWT_EXPIRES_HOURS: int = int(os.getenv("JWT_EXPIRES_HOURS", "24"))

    _default_db = f"sqlite:///{(BASE_DIR / 'smartstock.db').as_posix()}"
    DATABASE_URL: str = _normalize_database_url(
        os.getenv("DATABASE_URL", _default_db)
    )

    DEMO_CITY: str = os.getenv("DEMO_CITY", "Hyderabad")
    DEMO_COUNTRY_CODE: str = os.getenv("DEMO_COUNTRY_CODE", "IN")
    DEMO_OWNER_EMAIL: str = os.getenv("DEMO_OWNER_EMAIL", "demo.owner@smartstock.app")
    DEMO_OWNER_PASSWORD: str = os.getenv("DEMO_OWNER_PASSWORD", "DemoOwner123!")
    DEMO_MANAGER_EMAIL: str = os.getenv("DEMO_MANAGER_EMAIL", "demo.manager@smartstock.app")
    DEMO_MANAGER_PASSWORD: str = os.getenv("DEMO_MANAGER_PASSWORD", "DemoManager123!")
    DEMO_STAFF1_EMAIL: str = os.getenv("DEMO_STAFF1_EMAIL", "demo.staff1@smartstock.app")
    DEMO_STAFF2_EMAIL: str = os.getenv("DEMO_STAFF2_EMAIL", "demo.staff2@smartstock.app")
    DEMO_STAFF_PASSWORD: str = os.getenv("DEMO_STAFF_PASSWORD", "DemoStaff123!")
    DEMO_MANAGER2_EMAIL: str = os.getenv("DEMO_MANAGER2_EMAIL", "demo.manager2@smartstock.app")
    DEMO_MANAGER2_PASSWORD: str = os.getenv("DEMO_MANAGER2_PASSWORD", DEMO_MANAGER_PASSWORD)
    DEMO_STAFF3_EMAIL: str = os.getenv("DEMO_STAFF3_EMAIL", "demo.staff3@smartstock.app")
    DEMO_STAFF3_PASSWORD: str = os.getenv("DEMO_STAFF3_PASSWORD", DEMO_STAFF_PASSWORD)
    DEMO_SCALE_TOKEN: str = os.getenv("DEMO_SCALE_TOKEN", "")
    DEMO_SUPPLIER_PHONE: str = os.getenv("DEMO_SUPPLIER_PHONE", "919000000000")

    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-3-flash-preview")
    CALENDARIFIC_API_KEY: str = os.getenv("CALENDARIFIC_API_KEY", "")
    CORS_ORIGINS: str = os.getenv("CORS_ORIGINS", "*")
    PUBLIC_DEVICE_URL: str = os.getenv("PUBLIC_DEVICE_URL", "")
    DEVICE_OFFLINE_MINUTES: int = int(os.getenv("DEVICE_OFFLINE_MINUTES", "30"))

    MODELS_DIR: Path = BASE_DIR / "models_store"
    RESULTS_DIR: Path = BASE_DIR / "results"
    CONFIG_DIR: Path = BASE_DIR / "config"


_DEFAULT_SECRETS = {
    "",
    "dev-secret-key-smartstock-change-me-32b",
    "dev-jwt-secret-key-smartstock-change-me-32b",
    "change-me-in-production",
    "change-me-jwt-secret-key",
    "dev-secret-key-smartstock-local-32bytes",
    "dev-jwt-secret-smartstock-local-32bytes",
}
_DEFAULT_DEMO_PASSWORDS = {
    "",
    "DemoOwner123!",
    "DemoManager123!",
    "DemoStaff123!",
}


def is_production_env() -> bool:
    """Return True only when FLASK_ENV is explicitly set to 'production'."""
    return os.getenv("FLASK_ENV", Config.FLASK_ENV).strip().lower() == "production"


def min_password_length() -> int:
    """Enforce 8+ character passwords in production, preserving 6+ in dev/test."""
    return 8 if is_production_env() else 6


def get_device_offline_minutes() -> int:
    """Single offline threshold (minutes) shared by Devices page and device_offline alert."""
    raw = os.getenv("DEVICE_OFFLINE_MINUTES", str(Config.DEVICE_OFFLINE_MINUTES)).strip()
    try:
        return max(1, int(raw))
    except ValueError:
        return 30


def detect_lan_ipv4() -> str:
    """Return host LAN IPv4 address (never 127.0.0.1 / localhost)."""
    candidates: list[str] = []
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if ip and not ip.startswith("127.") and not ip.startswith("169.254."):
                candidates.append(ip)
    except Exception:
        pass
    for prefix in ("192.168.", "10.", "172."):
        for ip in candidates:
            if ip.startswith(prefix):
                return ip
    if candidates:
        return candidates[0]
    return "192.168.1.100"


def get_public_device_url() -> str:
    """Return URL for ESP32 secrets.h (PUBLIC_DEVICE_URL env, else detected LAN IPv4; never localhost)."""
    explicit = os.getenv("PUBLIC_DEVICE_URL", Config.PUBLIC_DEVICE_URL).strip().rstrip("/")
    if explicit and "localhost" not in explicit.lower() and "127.0.0.1" not in explicit:
        return explicit
    port = int(os.getenv("PORT", str(Config.PORT)) or 5000)
    return f"http://{detect_lan_ipv4()}:{port}"


def parse_cors_origins(raw: str | None = None) -> str | list[str]:
    """Parse CORS_ORIGINS into '*' or a cleaned list of allowed origins."""
    val = (os.getenv("CORS_ORIGINS", Config.CORS_ORIGINS) if raw is None else raw).strip()
    if not val or val == "*":
        return "*"
    origins = [o.strip() for o in val.split(",") if o.strip()]
    return origins or "*"


def validate_production_config() -> None:
    """Fail fast in production if secrets, CORS_ORIGINS, or demo passwords remain unsafe."""
    if not is_production_env():
        return

    secret_key = os.getenv("SECRET_KEY", Config.SECRET_KEY).strip()
    jwt_secret = os.getenv("JWT_SECRET", Config.JWT_SECRET).strip()
    if secret_key in _DEFAULT_SECRETS:
        raise RuntimeError("Production configuration error: SECRET_KEY must be set to a non-default secret.")
    if jwt_secret in _DEFAULT_SECRETS:
        raise RuntimeError("Production configuration error: JWT_SECRET must be set to a non-default secret.")

    cors_raw = os.getenv("CORS_ORIGINS", Config.CORS_ORIGINS).strip()
    if not cors_raw or cors_raw == "*" or "*" in [o.strip() for o in cors_raw.split(",")]:
        raise RuntimeError("Production configuration error: CORS_ORIGINS must be explicitly set (not '*').")

    for var_name, fallback in (
        ("DEMO_OWNER_PASSWORD", Config.DEMO_OWNER_PASSWORD),
        ("DEMO_MANAGER_PASSWORD", Config.DEMO_MANAGER_PASSWORD),
        ("DEMO_STAFF_PASSWORD", Config.DEMO_STAFF_PASSWORD),
    ):
        val = os.getenv(var_name, fallback).strip()
        if val in _DEFAULT_DEMO_PASSWORDS:
            raise RuntimeError(f"Production configuration error: {var_name} must not use the default password.")


validate_production_config()
