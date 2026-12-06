import asyncio
import hashlib
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from app import store
from app.workflows import jobs
from test_api import H, finish_job, make_invoice


@pytest.mark.storage_compat
def test_queue_deduplicates_and_recovers_after_restart(client, auth, register_owner, no_network):
    invoice = make_invoice(client, auth)
    path = f"{H}/cases/{invoice['case_id']}/run"
    response = client.post(path, headers=auth)
    assert response.status_code == 202 and response.json()["status"] == "queued"
    job_id = response.json()["id"]
    assert client.post(path, headers=auth).json()["id"] == job_id
    url = f"{H}/recovery/jobs/{job_id}"
    assert client.get(url, headers=register_owner()).status_code == 404
    store.jobs.update(job_id, invoice["org_id"], {"status": "running"})
    store.init()
    jobs.recover_interrupted()
    recovered = client.get(url, headers=auth).json()
    assert recovered["status"] == "retrying" and "Interrupted" in recovered["phase"]
    assert finish_job(client, auth, response)["status"] == "completed"
    assert not asyncio.run(jobs.work_once())


def test_interrupted_demo_is_not_replayed(client, auth):
    first = client.post(f"{H}/demo/run", headers=auth, json={})
    job_id = first.json()["id"]
    store.jobs.update(job_id, None, {"status": "running"})
    jobs.recover_interrupted()
    assert not asyncio.run(jobs.work_once())
    result = client.get(f"{H}/recovery/jobs/{job_id}", headers=auth).json()
    assert result["status"] == "interrupted"
    assert client.post(f"{H}/demo/run", headers=auth, json={}).json()["id"] != job_id


@pytest.mark.storage_compat
def test_pdf_survives_database_reopen_and_enforces_integrity(client, auth, register_owner, monkeypatch):
    invoice = make_invoice(client, auth)
    report = client.post(f"{H}/cases/{invoice['case_id']}/reports", headers=auth).json()
    assert "path" not in report
    url = f"{H}/reports/{report['id']}/download"
    store.close()
    store.init()
    reply = client.get(url, headers=auth)
    assert reply.status_code == 200 and reply.content.startswith(b"%PDF")
    assert hashlib.sha256(reply.content).hexdigest() == report["sha256"]
    assert client.get(url, headers=register_owner()).status_code == 404
    monkeypatch.setattr(store, "get_pdf", lambda *_: b"corrupt")
    assert client.get(url, headers=auth).status_code == 500


def test_job_poll_reads_committed_status_while_worker_holds_write_lock(client, auth, monkeypatch):
    invoice = make_invoice(client, auth)
    accepted = client.post(f"{H}/cases/{invoice['case_id']}/run", headers=auth).json()
    report = client.post(f"{H}/cases/{invoice['case_id']}/reports", headers=auth).json()
    entered = threading.Event()
    release = threading.Event()

    async def review(*args, **kwargs):
        with store.atomic():
            entered.set()
            assert release.wait(8)
        return {"mode": "deterministic"}

    monkeypatch.setattr(jobs.recovery, "run", review)
    with ThreadPoolExecutor() as pool:
        worker = pool.submit(lambda: asyncio.run(jobs.work_once()))
        try:
            assert entered.wait(3)
            poll = pool.submit(client.get, f"{H}/recovery/jobs/{accepted['id']}", headers=auth)
            assert poll.result(timeout=2).json()["status"] == "running"
            for path in ("/dashboard", f"/cases/{invoice['case_id']}", f"/reports/{report['id']}/download"):
                read = pool.submit(client.get, H + path, headers=auth)
                assert read.result(timeout=2).status_code == 200
        finally:
            release.set()
        assert worker.result(timeout=3)


def test_synthetic_demo_skips_providers_and_preserves_policy(client, auth, monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("Synthetic demo contacted an external integration")

    monkeypatch.setattr(jobs.demo.InvestigationAgent, "investigate", unexpected)
    monkeypatch.setattr(jobs.demo, "notify_n8n", unexpected)
    response = client.put(f"{H}/settings", json={"max_auto_discount_pct": 90, "reminders_authorised": False}, headers=auth)
    assert response.status_code == 200
    accepted = client.post(f"{H}/demo/run", headers=auth, json={"buyer_domain": "example.com"})
    job = finish_job(client, auth, accepted)
    assert job["status"] == "completed", job
    result = job["result"]
    assert result["mode"] == "synthetic" and result["verified"] and result["awaiting_approval"]
    case = client.get(f"{H}/cases/{result['case_id']}", headers=auth).json()
    assert case["buyer"]["verification"] is None
    assert case["invoice"]["outstanding"] == "85000.00"
    assert not any(message["direction"] == "outbound" for message in case["messages"])
    assert len(case["payments"]) == 1


def test_demo_payment_is_not_replayed_after_cancellation_and_reopen(client, auth, monkeypatch):
    run_demo = jobs.demo.run

    async def interrupted(*args, progress, **kwargs):
        def stop_after_payment(phase):
            assert phase
            if phase == "Planning recovery and simulating reminder":
                raise asyncio.CancelledError
            progress(phase)

        await run_demo(*args, progress=stop_after_payment, **kwargs)

    monkeypatch.setattr(jobs.demo, "run", interrupted)
    accepted = client.post(f"{H}/demo/run", headers=auth, json={}).json()
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(jobs.work_once())
    assert len(store.payments.list(None)) == 1
    store.close()
    store.init()
    jobs.recover_interrupted()
    assert not asyncio.run(jobs.work_once())
    job = client.get(f"{H}/recovery/jobs/{accepted['id']}", headers=auth).json()
    assert job["status"] == "interrupted"
    assert len(store.payments.list(None)) == 1
