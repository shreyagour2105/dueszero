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
                     help="Run marked storage tests in uniquely named tables at DZ_TEST_TURSO_URL")


@pytest.fixture(scope="session")
def turso_test_tables():
    from app.core.config import settings
    from app.integrations import turso
    from pydantic import SecretStr

    url = os.environ.get("DZ_TEST_TURSO_URL")
    if not url:
        pytest.fail("--turso-storage requires DZ_TEST_TURSO_URL")
    token = SecretStr(os.environ.get("DZ_TEST_TURSO_TOKEN", ""))
    prefix = f"dztest_{uuid.uuid4().hex}_"
    names = {name: prefix + name for name in (*store.TABLES, store.RECEIPTS_TABLE)}
    yield url, token, names

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(settings, "TURSO_DATABASE_URL", url)
        patch.setattr(settings, "TURSO_AUTH_TOKEN", token)
        connection = turso.connect()
        try:
            for name in names.values():
                connection.execute(f"DROP TABLE IF EXISTS {name}")
        finally:
            connection.close()


@pytest.fixture()
def db(tmp_path, monkeypatch, request):
    from app.core.config import settings
    remote = (request.config.getoption("--turso-storage")
              and request.node.get_closest_marker("storage_compat") is not None)
    monkeypatch.setattr(settings, "DATABASE_PATH", str(tmp_path / "t.db"))
    monkeypatch.setattr(settings, "DATABASE_BACKEND", "turso" if remote else "sqlite")
    if remote:
        url, token, names = request.getfixturevalue("turso_test_tables")
        monkeypatch.setattr(settings, "TURSO_DATABASE_URL", url)
        monkeypatch.setattr(settings, "TURSO_AUTH_TOKEN", token)
        monkeypatch.setattr(settings, "N8N_BASE_URL", None)
        monkeypatch.setattr(settings, "RECOVERY_MODEL_PROVIDER", "deterministic")
        monkeypatch.setattr(settings, "RECOVERY_MODEL_REQUIRED", False)
        for table in vars(store).values():
            if isinstance(table, store.Table):
                monkeypatch.setattr(table, "name", names[table.name])
        monkeypatch.setattr(store, "TABLES", [names[name] for name in store.TABLES])
        monkeypatch.setattr(store, "RECEIPTS_TABLE", names[store.RECEIPTS_TABLE])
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
def fake_buyer_providers(monkeypatch):
    """Provide stable buyer evidence without calling sponsor APIs."""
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


@pytest.fixture()
def no_network(monkeypatch, fake_buyer_providers):
    """Keep recovery unit tests independent of provider credentials."""
    from app.core.config import settings

    monkeypatch.setattr(settings, "RECOVERY_MODEL_PROVIDER", "deterministic")
    monkeypatch.setattr(settings, "RECOVERY_MODEL_REQUIRED", False)
    monkeypatch.setattr(settings, "N8N_BASE_URL", None)
