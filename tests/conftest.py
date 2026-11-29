"""Pytest configuration with isolated per-test SQLite or TEST_DATABASE_URL databases and offline mocks."""

import os
import pytest
import socket
from sqlalchemy import text

from backend.app import create_app
from backend.config import Config
from backend.db import SessionLocal, configure_db, engine
from backend.external import geocode as _geocode_mod
from backend.external import weather as _weather_mod
from tests.fixtures.sample_data import seed_test_world

ORIGINAL_GEOCODE_CITY = _geocode_mod.geocode_city


def _reset_postgres_schema(db_url: str) -> None:
    """Drop and recreate public schema so every test begins on a clean Postgres DB."""
    from sqlalchemy import create_engine
    from backend.db import _sqlalchemy_url

    tmp_eng = create_engine(_sqlalchemy_url(db_url), future=True)
    try:
        with tmp_eng.begin() as conn:
            conn.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
            conn.execute(text("CREATE SCHEMA public"))
    finally:
        tmp_eng.dispose()


@pytest.fixture(autouse=True)
def mock_external_network(monkeypatch):
    """Prevent all external HTTP calls during tests (offline safe)."""
    monkeypatch.setattr(
        _geocode_mod,
        "geocode_city",
        lambda city, country_code=None, db=None: [
            {
                "name": "Hyderabad",
                "country_code": "IN",
                "admin1": "Telangana",
                "lat": 17.38405,
                "lon": 78.45636,
                "timezone": "Asia/Kolkata",
            }
        ],
    )
    monkeypatch.setattr(_weather_mod, "get_archive_weather", lambda *a, **kw: {})
    monkeypatch.setattr(_weather_mod, "get_forecast_weather", lambda *a, **kw: {})
    monkeypatch.delenv("CALENDARIFIC_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(Config, "CALENDARIFIC_API_KEY", "")
    monkeypatch.setattr(Config, "GEMINI_API_KEY", "")

    real_connect = socket.socket.connect

    def _offline_guard(self, address):
        host = address[0] if isinstance(address, tuple) and address else ""
        if host and host not in ("127.0.0.1", "localhost", "::1"):
            raise RuntimeError(f"Offline test blocked external socket connect to {address!r}")
        return real_connect(self, address)

    monkeypatch.setattr(socket.socket, "connect", _offline_guard)


@pytest.fixture()
def app(tmp_path):
    test_db_url = os.getenv("TEST_DATABASE_URL", "").strip()
    if test_db_url:
        configure_db(test_db_url)
        from backend.db import engine as current_engine

        if current_engine.dialect.name == "postgresql":
            SessionLocal.remove()
            current_engine.dispose()
            _reset_postgres_schema(test_db_url)
        flask_app = create_app({"TESTING": True, "DATABASE_URL": test_db_url})
    else:
        db_file = tmp_path / "test_smartstock.db"
        flask_app = create_app({"TESTING": True, "DATABASE_URL": f"sqlite:///{db_file.as_posix()}"})
    yield flask_app
    from backend.db import engine as active_engine

    SessionLocal.remove()
    active_engine.dispose()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def world(app):
    return seed_test_world()


def auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
