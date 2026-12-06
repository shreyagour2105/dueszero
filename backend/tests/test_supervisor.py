import json

import httpx
import pytest

from app import store
from app.core.config import settings
from test_api import H, make_invoice


def _provider(monkeypatch, actions):
    real_client = httpx.AsyncClient
    observed = []

    def respond(request):
        assert request.url.path.endswith("/chat/completions")
        body = json.loads(request.content)
        observed.append(json.loads(body["messages"][1]["content"]))
        action, basis = next(actions)
        return httpx.Response(200, json={"choices": [{"message": {"tool_calls": [{
            "type": "function", "function": {"name": action, "arguments": json.dumps({"basis": basis})},
        }]}}]})

    monkeypatch.setattr(settings, "RECOVERY_MODEL_PROVIDER", "openai-compatible")
    monkeypatch.setattr(settings, "LANGGRAPH_MODEL", "model-test")
    monkeypatch.setattr(settings, "RECOVERY_MODEL_BASE_URL", "https://example.com/v1")
    monkeypatch.setattr(settings, "RECOVERY_MODEL_API_KEY", "test-model-secret")
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: real_client(
        transport=httpx.MockTransport(respond), **kwargs,
    ))
    return observed


def test_model_selects_tools_and_replans_after_evidence(client, auth, no_network, monkeypatch):
    seen = _provider(monkeypatch, iter([
        ("plan", "overdue"), ("investigate", "need_evidence"),
        ("plan", "evidence_changed"), ("finish", "already_reviewed"),
    ]))
    inv = make_invoice(client, auth)
    case_id = inv["case_id"]
    # The model can request investigation before or after planning.
    response = client.post(f"{H}/cases/{case_id}/run", headers=auth)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["mode"] == "llm_supervised"
    assert result["reminder"] is None
    assert result["plan"]["buyer_verification"] == "verified"
    assert seen[2]["outcomes"][1]["outcome"]["crustdata"] == "verified"
    run = store.recovery_runs.get(result["run_id"], inv["org_id"])
    assert [row["action"] for row in run["steps"]] == ["plan", "investigate", "plan"]
    assert "test-model-secret" not in json.dumps(run)


def test_unregistered_model_tool_runs_fallback_without_financial_mutation(client, auth, no_network, monkeypatch):
    _provider(monkeypatch, iter([("record_payment", "overdue")]))
    inv = make_invoice(client, auth)
    result = client.post(f"{H}/cases/{inv['case_id']}/run", headers=auth).json()
    assert result["mode"] == "deterministic_fallback"
    assert result["reminder"]["status"] == "simulated"
    assert client.get(f"{H}/invoices/{inv['id']}", headers=auth).json()["outstanding"] == inv["outstanding"]


@pytest.mark.storage_compat
def test_supervisor_resumes_persisted_checkpoint(client, auth, no_network, monkeypatch):
    from datetime import datetime, timedelta, timezone

    seen = _provider(monkeypatch, iter([("finish", "already_reviewed")]))
    invoice = make_invoice(client, auth)
    checkpoint = [{"action": "investigate", "basis": "need_evidence", "outcome": {"crustdata": "verified"}}]
    old = (datetime.now(timezone.utc) - timedelta(minutes=4)).isoformat()
    row = store.recovery_runs.insert(invoice["org_id"], {
        "case_id": invoice["case_id"], "status": "running", "created_at": old, "steps": checkpoint,
        "result": {"investigation": {"crustdata": {"status": "verified"}}, "plan": None, "reminder": None},
    })
    store.init()
    result = client.post(f"{H}/cases/{invoice['case_id']}/run", headers=auth).json()
    assert result["run_id"] == row["id"]
    assert seen[0]["outcomes"] == checkpoint
    assert store.recovery_runs.get(row["id"], invoice["org_id"])["status"] == "completed"


async def test_gemini_uses_google_endpoint_and_gemini_key(monkeypatch):
    from app.workflows.supervisor import choose

    real_client = httpx.AsyncClient

    def respond(request):
        assert str(request.url) == "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
        assert request.headers["authorization"] == "Bearer synthetic-gemini-key"
        body = json.loads(request.content)
        assert body["model"] == "synthetic-gemini-model"
        assert body["tool_choice"] == "required"
        assert "parallel_tool_calls" not in body
        return httpx.Response(200, json={"choices": [{"message": {"tool_calls": [{
            "type": "function", "function": {"name": "finish", "arguments": '{"basis":"already_reviewed"}'},
        }]}}]})

    monkeypatch.setattr(settings, "RECOVERY_MODEL_PROVIDER", "gemini")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "synthetic-gemini-key")
    monkeypatch.setattr(settings, "RECOVERY_MODEL_API_KEY", "unrelated-key")
    monkeypatch.setattr(settings, "RECOVERY_MODEL_BASE_URL", "https://unrelated.example/v1")
    monkeypatch.setattr(settings, "LANGGRAPH_MODEL", "synthetic-gemini-model")
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: real_client(
        transport=httpx.MockTransport(respond), **kwargs,
    ))
    assert await choose({}, ["finish"]) == ("finish", "already_reviewed")


def test_required_model_refuses_fallback(client, auth, no_network, monkeypatch):
    _provider(monkeypatch, iter([("record_payment", "overdue")]))
    monkeypatch.setattr(settings, "RECOVERY_MODEL_REQUIRED", True)
    inv = make_invoice(client, auth)
    path = f"{H}/cases/{inv['case_id']}"
    response = client.post(f"{path}/run", headers=auth)
    assert response.status_code == 503
    assert client.get(path, headers=auth).json()["messages"] == []
    runs = store.recovery_runs.list(inv["org_id"], case_id=inv["case_id"])
    assert runs[0]["status"] == "failed"
