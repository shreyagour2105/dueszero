import os
import sys
import uuid
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402

from app import store  # noqa: E402
from app.main import app  # noqa: E402


def pytest_addoption(parser):
    parser.addoption("--turso-storage", action="store_true",
                     help="Run marked storage tests against the dedicated DZ_TEST_TURSO_URL database")


@pytest.fixture()
def db(tmp_path, monkeypatch, request):
    from app.core.config import settings
    from pydantic import SecretStr

    remote = (request.config.getoption("--turso-storage")
              and request.node.get_closest_marker("storage_compat") is not None)
    monkeypatch.setattr(settings, "DATABASE_PATH", str(tmp_path / "t.db"))
    monkeypatch.setattr(settings, "DATABASE_BACKEND", "turso" if remote else "sqlite")
    if remote:
        url = os.environ.get("DZ_TEST_TURSO_URL")
        if not url:
            pytest.fail("--turso-storage requires DZ_TEST_TURSO_URL for a disposable libSQL database")
        monkeypatch.setattr(settings, "TURSO_DATABASE_URL", url)
        monkeypatch.setattr(settings, "TURSO_AUTH_TOKEN", SecretStr(os.environ.get("DZ_TEST_TURSO_TOKEN", "")))
        monkeypatch.setattr(settings, "N8N_BASE_URL", None)
        monkeypatch.setattr(settings, "RECOVERY_MODEL_PROVIDER", "deterministic")
        monkeypatch.setattr(settings, "RECOVERY_MODEL_REQUIRED", False)
    store.init()
    try:
        yield
    finally:
        store.init(":memory:")


@pytest.fixture()
def client(db):
    return TestClient(app)


@pytest.fixture()
def register_owner(client):
    def register(email=None):
        r = client.post("/api/v1/auth/register", json={
            "email": email or f"fixture-{uuid.uuid4().hex}@example.com",
            "password": "correct-horse", "name": "Owner", "business": "Test Mfg",
        })
        assert r.status_code == 201, r.text
        return {"Authorization": f"Bearer {r.json()['token']}"}

    return register


@pytest.fixture()
def auth(register_owner, request):
    if request.config.getoption("--turso-storage") and request.node.get_closest_marker("storage_compat"):
        return register_owner()
    return register_owner("owner@example.com")


@pytest.fixture()
def no_network(monkeypatch):
    """Replace third-party clients so unit tests never spend credits or need keys."""
    from app.engine import recovery

    class FakeCD:
        configured = True
        async def enrich_company(self, domain=None, name=None, fields=None):
            return {"data": [{"matches": [{"confidence_score": 0.97, "company_data": {"basic_info": {
                "name": "Fake Co", "primary_domain": domain or "fake.example", "website": "https://fake.example"}}}]}], "credits_used": "0"}

    class FakeOL:
        configured = False
    monkeypatch.setattr(recovery, "get_crustdata_client", lambda: FakeCD())
    monkeypatch.setattr(recovery, "OlostepClient", lambda: FakeOL())
