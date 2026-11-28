"""Pytest configuration with isolated per-test SQLite databases and offline mocks."""

import pytest

from backend.app import create_app
from backend.config import Config
from backend.db import SessionLocal, engine
from backend.external import geocode as _geocode_mod
from backend.external import weather as _weather_mod
from tests.fixtures.sample_data import seed_test_world

ORIGINAL_GEOCODE_CITY = _geocode_mod.geocode_city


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


@pytest.fixture()
def app(tmp_path):
    db_file = tmp_path / "test_smartstock.db"
    flask_app = create_app({"TESTING": True, "DATABASE_URL": f"sqlite:///{db_file.as_posix()}"})
    yield flask_app
    SessionLocal.remove()
    engine.dispose()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def world(app):
    return seed_test_world()


def auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
