"""Shared fixtures: run the API against a throwaway SQLite database."""

import os
import tempfile

# Must be set before any src module reads settings.
_DB_DIR = tempfile.mkdtemp(prefix="upscale-test-")
os.environ["DATABASE_URL"] = f"sqlite:///{_DB_DIR}/test.db"
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.pop("GOOGLE_CLIENT_ID", None)
os.environ.pop("GOOGLE_CLIENT_SECRET", None)

import pytest  # noqa: E402


@pytest.fixture()
def app_client():
    from fastapi.testclient import TestClient
    from src.app import app
    from src.db import Base, engine

    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with TestClient(app) as client:
        yield client


@pytest.fixture()
def db_session():
    from src.db import SessionLocal

    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
