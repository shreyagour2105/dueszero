import socketserver
import threading

import pytest
from fastapi.testclient import TestClient

from app import store
from app.core.config import settings
from app.main import app


def test_stalled_turso_does_not_block_health_or_preflight(monkeypatch):
    pytest.importorskip("libsql")
    requested = threading.Event()
    release = threading.Event()

    class StalledTurso(socketserver.BaseRequestHandler):
        def handle(self):
            requested.set()
            release.wait(10)

    with socketserver.ThreadingTCPServer(("127.0.0.1", 0), StalledTurso) as server:
        server.daemon_threads = True
        listener = threading.Thread(target=server.serve_forever, daemon=True)
        listener.start()
        try:
            monkeypatch.setattr(settings, "DATABASE_BACKEND", "turso")
            monkeypatch.setattr(settings, "TURSO_DATABASE_URL", f"http://127.0.0.1:{server.server_address[1]}")
            monkeypatch.setattr(settings, "TURSO_OPERATION_TIMEOUT", 1.0)
            origin = "http://localhost:3000"
            with TestClient(app) as client:
                assert requested.wait(3)
                assert client.get("/health").json()["storage_ready"] is False
                assert client.get("/ready").status_code == 503
                response = client.post("/api/v1/auth/login", json={}, headers={"Origin": origin})
                assert response.status_code == 503
                assert response.json()["detail"]["code"] == "storage_starting"
                assert response.headers["access-control-allow-origin"] == origin
                preflight = client.options("/api/v1/auth/login", headers={
                    "Origin": origin, "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "content-type",
                })
                assert preflight.status_code == 200
                assert preflight.headers["access-control-allow-origin"] == origin
                assert not release.is_set()
                runtime = app.state.runtime
            assert not runtime.thread.is_alive()
        finally:
            release.set()
            server.shutdown()


def test_api_operational_error_has_cors_headers(client, monkeypatch):
    from app.integrations.turso import StorageUnavailable

    def unavailable(*_):
        raise StorageUnavailable("private upstream details")

    monkeypatch.setattr(store.users, "list", unavailable)
    origin = "http://localhost:3000"
    response = client.post("/api/v1/auth/login", json={"email": "test@example.com", "password": "ignored"},
                           headers={"Origin": origin})
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "storage_unavailable"
    assert "private upstream" not in response.text
    assert response.headers["access-control-allow-origin"] == origin
