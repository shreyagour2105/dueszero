"""Durable queue for the single worker configured by the Render blueprint."""
import asyncio
import logging

from app import store
from app.engine import demo
from app.workflows import recovery
from app.workflows.supervisor import ModelUnavailable

LOG = logging.getLogger(__name__)


def enqueue(org, kind, case_id=None, **inputs):
    with store.atomic():
        active = store.find_jobs(("queued", "running"), org=org, kind=kind, case_id=case_id, limit=1)
        if active:
            return active[0]
        return store.jobs.insert(org, {
            "kind": kind, "case_id": case_id, "inputs": inputs, "status": "queued",
            "phase": "Waiting for a worker", "result": None, "error": None,
        })


def public(job):
    return {key: job[key] for key in ("id", "status", "phase", "result", "error")}


def recover_interrupted():
    # Called once at startup. Deployment must use one worker and one replica.
    with store.atomic():
        for job in store.find_jobs(("running",)):
            if job["kind"] == "demo":
                # The demo creates synthetic records in committed phases. Do not replay
                # those writes or outbound webhooks after an ambiguous interruption.
                patch = {"status": "failed", "phase": "Interrupted",
                         "error": "The demo was interrupted. Start a new synthetic demo."}
            else:
                patch = {"status": "queued", "phase": "Waiting to resume"}
            store.jobs.update(job["id"], job["org_id"], patch)


async def work_once():
    with store.atomic():
        queued = store.find_jobs(("queued",), limit=1)
        if not queued:
            return False
        job = queued[0]
        store.jobs.update(job["id"], job["org_id"], {"status": "running", "phase": "Starting"})

    org, job_id = job["org_id"], job["id"]

    def progress(phase):
        store.jobs.update(job_id, org, {"phase": phase})

    try:
        if job["kind"] == "demo":
            result = await demo.run(org, **job["inputs"], progress=progress)
        else:
            progress("Reviewing the case")
            result = await recovery.run(org, job["case_id"], resume=True)
        patch = {"status": "completed", "phase": "Complete", "result": result}
    except ModelUnavailable as exc:
        patch = {"status": "failed", "phase": "Model unavailable", "error": str(exc)}
    except Exception as exc:
        LOG.error("Recovery job %s failed (%s)", job_id, type(exc).__name__)
        patch = {"status": "failed", "phase": "Failed",
                 "error": "Recovery could not complete. Check case activity and try again."}
    # Retain the result in memory if persistence is temporarily unavailable.
    while True:
        try:
            store.jobs.update(job_id, org, patch)
            return True
        except Exception as exc:
            LOG.error("Could not persist recovery job %s (%s)", job_id, type(exc).__name__)
            await asyncio.sleep(2)


async def run_worker():
    while True:
        try:
            if await work_once():
                await asyncio.sleep(0)
                continue
        except Exception as exc:
            LOG.error("Recovery queue operation failed (%s)", type(exc).__name__)
        await asyncio.sleep(1)
