import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402

from app import store  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture()
def db(tmp_path, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "DATABASE_PATH", str(tmp_path / "t.db"))
    store.init(str(tmp_path / "t.db"))
    yield
    store.init(":memory:")


@pytest.fixture()
def client(db):
    return TestClient(app)


@pytest.fixture()
def auth(client):
    r = client.post("/api/v1/auth/register", json={"email": "owner@example.com", "password": "correct-horse", "name": "Owner", "business": "Test Mfg"})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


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
