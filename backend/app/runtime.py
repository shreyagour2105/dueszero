"""Keep blocking storage initialization and queue work off the HTTP loop."""
import asyncio
import logging
import threading
import time
from contextlib import suppress

from app import store
from app.core.config import settings
from app.workflows import jobs
from app.workflows.recovery import run_scheduler

LOG = logging.getLogger("uvicorn.error")


class Runtime:
    def __init__(self):
        self.ready = threading.Event()
        self.stopped = threading.Event()
        self.thread = threading.Thread(target=self._run, name="dueszero-runtime", daemon=True)
        self.loop = None
        self.task = None

    def start(self):
        self.thread.start()

    async def stop(self):
        self.stopped.set()
        if self.loop and self.task:
            with suppress(RuntimeError):
                self.loop.call_soon_threadsafe(self.task.cancel)
        await asyncio.to_thread(self.thread.join, 2)
        if self.thread.is_alive():
            LOG.warning("Storage runtime still draining after shutdown deadline")

    def _run(self):
        try:
            asyncio.run(self._serve())
        except asyncio.CancelledError:
            pass

    async def _serve(self):
        self.loop = asyncio.get_running_loop()
        self.task = asyncio.current_task()
        delay = 1
        try:
            while not self.stopped.is_set():
                started = time.monotonic()
                try:
                    store.init()
                    jobs.recover_interrupted()
                except Exception as exc:
                    LOG.warning("Storage startup failed (%s) after %.2fs. Retrying in %ss",
                                type(exc).__name__, time.monotonic() - started, delay)
                    await asyncio.sleep(delay)
                    delay = min(delay * 2, 10)
                else:
                    if self.stopped.is_set():
                        return
                    self.ready.set()
                    LOG.info("%s storage ready after %.2fs", settings.DATABASE_BACKEND, time.monotonic() - started)
                    async with asyncio.TaskGroup() as workers:
                        workers.create_task(jobs.run_worker())
                        workers.create_task(run_scheduler(settings.RECOVERY_INTERVAL_SECONDS, jobs.enqueue))
                    return
        finally:
            self.ready.clear()
            store.close()
