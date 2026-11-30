"""Shared test setup: no .env, no keys, the mock providers, a fresh database for every test."""

import pytest

from app import config, db
from app.config import Settings


@pytest.fixture(autouse=True)
def isolated_settings(tmp_path, monkeypatch):
    """Every test runs without .env and without any key, so only the mocks are used."""
    monkeypatch.setattr(config, "ENV_FILE", None)
    monkeypatch.setattr(config, "SECRETS_DIR", None)
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    monkeypatch.setenv("FILES_DIR", str(tmp_path / "files"))
    monkeypatch.setenv("DATA_ENCRYPTION_KEY", "tests-only-key")
    monkeypatch.setenv("BORROWER_CASE_CONTRACTS", "true")
    config.get_settings.cache_clear()
    db.reset_engine()
    yield
    db.reset_engine()
    config.get_settings.cache_clear()


@pytest.fixture
def database():
    """A fresh database with every table."""
    db.init_db()
    return db


@pytest.fixture
def client():
    """The app, started on the test database."""
    from fastapi.testclient import TestClient

    from app.main import create_app

    with TestClient(create_app()) as test_client:
        yield test_client
