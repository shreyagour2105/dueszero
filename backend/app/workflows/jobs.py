"""Durable queue for the single worker configured by the Render blueprint."""
import asyncio
import logging
import time

from app import store
from app.engine import demo
from app.integrations.turso import StorageUnavailable
from app.workflows import recovery
from app.workflows.supervisor import ModelUnavailable

LOG = logging.getLogger("uvicorn.error")
MAX_ATTEMPTS = 3


def enqueue(org, kind, case_id=None, **inputs):
    with store.atomic():
        active = store.find_jobs(("queued", "running", "retrying"), org=org, kind=kind, case_id=case_id)
        for job in active:
            if kind != "demo" or job["inputs"].get("mode", "live") == inputs["mode"]:
                return job
        return store.jobs.insert(org, {
            "kind": kind, "case_id": case_id, "inputs": inputs, "status": "queued", "attempts": 0,
            "phase": "Waiting for a worker", "result": None, "error": None,
        })


def public(job):
    return {**{key: job[key] for key in ("id", "status", "phase", "result", "error")},
            "error_code": job.get("error_code")}


def _interrupted(job):
    if job["kind"] == "demo":
        return {"status": "interrupted", "phase": "Demo interrupted", "error_code": "interrupted",
                "error": "The demo stopped before completion. Any committed synthetic records were retained."}
    if job.get("attempts", 1) >= MAX_ATTEMPTS:
        return {"status": "failed", "phase": "Resume limit reached", "error_code": "interrupted",
                "error": "The case review was interrupted repeatedly. Check case activity before starting a new review."}
    return {"status": "retrying", "phase": "Interrupted. Waiting to resume",
            "error": None, "error_code": None}


def recover_interrupted():
    # The production blueprint runs one application instance and one queue worker.
    for job in store.find_jobs(("running",)):
        patch = _interrupted(job)
        store.jobs.update(job["id"], job["org_id"], patch)
        LOG.info("Recovered recovery job %s as %s after restart", job["id"], patch["status"])


async def work_once():
    queued = store.find_jobs(("queued", "retrying"), limit=1)
    if not queued:
        return False
    with store.atomic():
        job = store.jobs.get(queued[0]["id"], queued[0]["org_id"])
        if job["status"] not in {"queued", "retrying"}:
            return False
        previous_attempts = job.get("attempts", int(job["status"] == "retrying"))
        job = store.jobs.update(job["id"], job["org_id"], {
            "status": "running", "phase": "Resuming" if previous_attempts else "Starting",
            "attempts": previous_attempts + 1,
        })

    org, job_id = job["org_id"], job["id"]
    started = time.monotonic()

    def progress(phase):
        store.jobs.update(job_id, org, {"phase": phase})

    try:
        if job["kind"] == "demo":
            result = await demo.run(org, **job["inputs"], progress=progress)
        else:
            progress("Reviewing the case")
            result = await recovery.run(org, job["case_id"], resume=True, job_id=job_id)
        patch = {"status": "completed", "phase": "Complete", "result": result}
    except asyncio.CancelledError:
        # Startup handles hard kills and graceful cancellation alike. Never replay a demo.
        LOG.info("Shutdown interrupted recovery job %s", job_id)
        raise
    except ModelUnavailable as exc:
        patch = {"status": "failed", "phase": "Provider error", "error": str(exc), "error_code": "provider"}
    except (StorageUnavailable, store.StoreBusy):
        patch = _interrupted(job)
        if patch["status"] == "retrying":
            patch["phase"] = "Database temporarily unavailable. Waiting to retry"
            await asyncio.sleep(2 ** job["attempts"])
    except Exception as exc:
        LOG.error("Recovery job %s failed (%s)", job_id, type(exc).__name__)
        patch = {"status": "failed", "phase": "Execution failed", "error_code": "execution",
                 "error": "Recovery could not complete. Check case activity before starting a new review."}

    # Retry persisting this outcome without running the workflow again.
    delay = 1
    while True:
        try:
            store.jobs.update(job_id, org, patch)
            LOG.info("Recovery job %s %s after %.2fs (attempt %d)",
                     job_id, patch["status"], time.monotonic() - started, job["attempts"])
            return True
        except (StorageUnavailable, store.StoreBusy) as exc:
            LOG.warning("Could not persist recovery job %s (%s)", job_id, type(exc).__name__)
            await asyncio.sleep(delay)
            delay = min(delay * 2, 15)


async def run_worker():
    while True:
        try:
            if await work_once():
                await asyncio.sleep(0)
                continue
        except Exception as exc:
            LOG.error("Recovery queue operation failed (%s)", type(exc).__name__)
        await asyncio.sleep(2)
