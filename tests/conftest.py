"""Pytest configuration with isolated per-test SQLite databases."""

import pytest

from backend.app import create_app
from backend.db import SessionLocal, engine
from tests.fixtures.sample_data import seed_test_world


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
