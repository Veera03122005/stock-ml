"""Application configuration loaded from environment variables."""

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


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

    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    CALENDARIFIC_API_KEY: str = os.getenv("CALENDARIFIC_API_KEY", "")
    CORS_ORIGINS: str = os.getenv("CORS_ORIGINS", "*")

    MODELS_DIR: Path = BASE_DIR / "models_store"
    RESULTS_DIR: Path = BASE_DIR / "results"
    CONFIG_DIR: Path = BASE_DIR / "config"
