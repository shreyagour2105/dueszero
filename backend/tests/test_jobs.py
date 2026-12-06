import asyncio
import hashlib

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
    assert client.get(url, headers=auth).json()["phase"] == "Waiting to resume"
    assert finish_job(client, auth, response)["status"] == "completed"
    assert not asyncio.run(jobs.work_once())


def test_interrupted_demo_is_not_replayed(client, auth):
    first = client.post(f"{H}/demo/run", headers=auth, json={})
    job_id = first.json()["id"]
    store.jobs.update(job_id, None, {"status": "running"})
    jobs.recover_interrupted()
    assert not asyncio.run(jobs.work_once())
    result = client.get(f"{H}/recovery/jobs/{job_id}", headers=auth).json()
    assert result["status"] == "failed"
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
