import os
import tempfile
from pathlib import Path

os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL",
    "sqlite:///"
    + str(Path(tempfile.mkdtemp(prefix="sentinel-tests-")) / "test.db").replace(
        "\\", "/"
    ),
)
os.environ["CACHE_BACKEND"] = "memory"
os.environ["JWT_SECRET"] = "test-only-secret-with-more-than-thirty-two-characters"
os.environ["DEMO_PASSWORD"] = "Sentinel@2026"
os.environ["COOKIE_SECURE"] = "false"

import pytest
from fastapi.testclient import TestClient
from app.cache import get_store
from app.db import Base, engine
from app.main import app
from app.seed import seed


@pytest.fixture(autouse=True)
def database():
    # TEST_DATABASE_URL must be a disposable, explicitly named test schema.
    if (
        not engine.url.drivername.startswith("sqlite")
        and engine.url.database != "sentinel_test"
    ):
        raise RuntimeError("Refusing to reset any database except sentinel_test")
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    get_store().data.clear()
    seed()
    yield
    engine.dispose()


@pytest.fixture
def client():
    with TestClient(
        app,
        base_url="http://localhost:5173",
        headers={"Origin": "http://localhost:5173"},
    ) as c:
        yield c


@pytest.fixture
def login(client):
    def authenticate(username="admin"):
        res = client.post(
            "/api/auth/login", json={"username": username, "password": "Sentinel@2026"}
        )
        assert res.status_code == 200, res.text
        return {"Authorization": "Bearer " + res.json()["access_token"]}

    return authenticate
