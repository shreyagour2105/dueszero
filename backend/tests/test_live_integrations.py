"""Optional real provider checks. Run with DZ_LIVE=1."""
import os

import pytest

pytestmark = pytest.mark.skipif(os.environ.get("DZ_LIVE") != "1", reason="set DZ_LIVE=1 to call live APIs")


async def test_crustdata_verifies_known_company():
    from app.integrations.crustdata import CrustdataClient

    client = CrustdataClient()
    if not client.configured:
        pytest.skip("CRUSTDATA_API_KEY unavailable")
    result = await client.enrich_company(domain="razorpay.com", fields=["basic_info"])
    match = result["data"][0]["matches"][0]
    assert match["company_data"]["basic_info"]["name"].lower().startswith("razorpay")


async def test_olostep_returns_public_markdown():
    from app.integrations.olostep import OlostepClient

    client = OlostepClient()
    if not client.configured:
        pytest.skip("OLOSTEP_API_KEY unavailable")
    result = await client.scrape("https://www.iana.org/help/example-domains")
    assert "documentation purposes" in " ".join(result["markdown"].lower().split())


async def test_n8n_acknowledges_signed_smoke_event():
    import hmac
    import json
    import time
    import uuid

    import httpx

    from app.core.config import settings
    from app.integrations import n8n

    if not n8n.configured() or os.environ.get("DZ_LIVE_N8N") != "1":
        pytest.skip("requires configured n8n test workflow and DZ_LIVE_N8N=1")
    for event in n8n.EVENTS:
        result = await n8n.trigger(event, {
            "test": True, "case_id": "synthetic-webhook-smoke", "source": "dueszero-smoke",
        })
        assert result["ok"], (event, result)
        print(f"{event} acknowledged event {result['event_id']}")

    event = "case.disputed"
    packet = {"event": event, "event_id": str(uuid.uuid4()), "sent_at": int(time.time()),
              "payload": {"test": True, "case_id": "synthetic-replay-smoke"}}
    url = f"{settings.N8N_BASE_URL.rstrip('/')}/webhook/dueszero-{event}"
    async with httpx.AsyncClient(timeout=15) as client:
        async def deliver(envelope, *, valid_signature=True):
            signed = json.dumps(envelope, separators=(",", ":"))
            signature = hmac.digest(settings.N8N_WEBHOOK_SECRET.encode(), signed.encode(), "sha256").hex()
            if not valid_signature:
                signature = ("1" if signature[0] == "0" else "0") + signature[1:]
            return await client.post(url, json={"signed": signed}, headers={n8n.SIGNATURE_HEADER: signature})

        invalid = await deliver(packet, valid_signature=False)
        assert invalid.status_code == 401
        expired = await deliver({**packet, "sent_at": packet["sent_at"] - n8n.REPLAY_WINDOW_SECONDS - 10})
        assert expired.status_code == 401
        for _ in range(2):
            response = await deliver(packet)
            assert response.status_code == 200
            assert response.json() == {"accepted": True, "event_id": packet["event_id"]}
        conflicting = await deliver({**packet, "payload": {"test": True}})
        assert conflicting.status_code == 409


async def test_model_returns_structured_tool_call(db, monkeypatch, fake_buyer_providers):
    from app import store
    from app.core.config import settings
    from app.engine.recovery import PlanningAgent, ReconciliationAgent, org_settings
    from app.workflows import recovery, supervisor

    if supervisor.mode() != "llm_supervised":
        if os.environ.get("DZ_REQUIRE_LIVE_MODEL") == "1":
            pytest.fail("Live model required. Configure provider, API key, model and any required base URL.")
        pytest.skip("requires configured tool-calling model")

    monkeypatch.setattr(settings, "N8N_BASE_URL", None)
    monkeypatch.setattr(settings, "RECOVERY_MODEL_REQUIRED", True)
    org = store.new_id()
    invoice = ReconciliationAgent.create_invoice(org, {
        "invoice_number": "LLM-SMOKE", "buyer_name": "Synthetic Buyer",
        "amount": "1000", "issue_date": "2026-01-01", "due_date": "2026-02-01",
    })
    case = store.cases.get(invoice["case_id"], org)
    store.settings_t.update(org_settings(org)["id"], org, {"reminders_authorised": False})
    initial_plan = PlanningAgent.build_plan(org, case, "Synthetic pre-evidence plan")
    assert initial_plan["buyer_verification"] != "verified"
    result = await recovery.run(org, invoice["case_id"])
    assert result["mode"] == "llm_supervised"
    calls = store.events.list(org, agent="supervisor", tool="choose_recovery_action", status="ok")
    assert calls, "Supervisor must record at least one validated live model tool call"
    assert all(event["detail"]["action"] in supervisor.TOOLS for event in calls)
    run = store.recovery_runs.get(result["run_id"], org)
    assert run["status"] == "completed"
    actions = [step["action"] for step in run["steps"]]
    assert "investigate" in actions and "plan" in actions, run["steps"]
    assert actions.index("investigate") < actions.index("plan"), run["steps"]
    assert run["steps"][actions.index("investigate")]["outcome"]["crustdata"] == "verified"
    assert result["plan"]["buyer_verification"] == "verified"

    # Separately exercise the gate even if the autonomous review chose to finish.
    action, basis = await supervisor.choose({"days_overdue": 120, "has_plan": True}, ["remind"])
    assert action == "remind"
    outcome = await supervisor.execute({
        "org_id": org, "case_id": case["id"], "run_id": run["id"], "result": run["result"],
        "steps": run["steps"], "action": action, "basis": basis, "unavailable": False,
    })
    assert outcome["result"]["reminder"] == {"status": "blocked", "rule": "reminder_not_authorised"}
    assert not store.messages.list(org, case_id=case["id"], direction="outbound")
