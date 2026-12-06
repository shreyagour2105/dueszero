"""DuesZero Backend - FastAPI Application Entry Point."""

import logging
import os
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from app import store
from app.api.v1 import auth, buyer_intelligence, cases, documents, health, invoices, ops, payments, watches
from app.core.config import settings
from app.engine.recovery import Denied, Invalid
from app.integrations.turso import StorageUnavailable
from app.runtime import Runtime
from app.workflows.supervisor import ModelUnavailable


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if settings.ENVIRONMENT == "production":
        origins = [origin.strip() for origin in settings.CORS_ORIGINS.split(",") if origin.strip()]
        if len(settings.SECRET_KEY) < 32 or len(set(settings.SECRET_KEY)) < 12:
            raise RuntimeError("Production SECRET_KEY must be a strong random value of at least 32 characters")
        if not origins or any(urlsplit(origin).scheme != "https" or not urlsplit(origin).hostname
                              or "*" in origin or urlsplit(origin).path for origin in origins):
            raise RuntimeError("Production CORS_ORIGINS must list explicit HTTPS origins")
    runtime = Runtime()
    _app.state.runtime = runtime
    runtime.start()
    try:
        yield
    finally:
        await runtime.stop()
        del _app.state.runtime


app = FastAPI(
    title="DuesZero API",
    description="Autonomous accounts receivable recovery platform for Indian MSMEs",
    version=settings.APP_VERSION,
    lifespan=lifespan,
)


def unavailable(code: str, message: str):
    return JSONResponse(status_code=503, content={"detail": {"code": code, "message": message}},
                        headers={"Retry-After": "3", "Cache-Control": "no-store"})


@app.middleware("http")
async def wait_for_storage(request: Request, call_next):
    runtime = getattr(request.app.state, "runtime", None)
    if (request.url.path.startswith(settings.API_V1_STR + "/")
            and request.url.path != settings.API_V1_STR + "/health"
            and runtime is not None and not runtime.ready.is_set()):
        return unavailable("storage_starting", "The API is waiting for its database. Try again shortly.")
    try:
        return await call_next(request)
    except Exception as exc:
        logging.getLogger("uvicorn.error").error("API request failed (%s)", type(exc).__name__)
        return JSONResponse(status_code=500, content={"detail": "The DuesZero API encountered an internal error."})


@app.exception_handler(StorageUnavailable)
async def _storage_unavailable(request: Request, _exc):
    logging.getLogger("uvicorn.error").warning("Turso operation did not complete")
    message = "The database did not respond. Try again shortly."
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        message = "The database did not respond. Check whether your change was saved before trying again."
    return unavailable("storage_unavailable", message)


@app.exception_handler(store.StoreBusy)
async def _store_busy(_, exc):
    return unavailable("storage_busy", "The database is busy. Try again shortly.")


# CORS - configure allowlists in production
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Retry-After"],
)

for module in (health, auth, invoices, payments, documents, cases, ops, buyer_intelligence, watches):
    app.include_router(module.router, prefix=settings.API_V1_STR)


@app.exception_handler(Invalid)
async def _invalid(_, exc: Invalid):
    return JSONResponse(status_code=422, content={"detail": str(exc)})


@app.exception_handler(Denied)
async def _denied(_, exc: Denied):
    return JSONResponse(status_code=403, content={"detail": exc.decision.reason})

@app.exception_handler(ModelUnavailable)
async def _model_unavailable(_, exc: ModelUnavailable):
    return JSONResponse(status_code=503, content={"detail": str(exc)})


@app.get("/", include_in_schema=False)
async def api_status():
    return {
        "service": "dueszero-backend",
        "status": "online",
        "version": settings.APP_VERSION,
        "health": "/health",
        "docs": app.docs_url,
    }


@app.get("/health")
async def health_check(request: Request):
    runtime = getattr(request.app.state, "runtime", None)
    return {
        "status": "healthy",
        "service": "dueszero-backend",
        "version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
        "storage_ready": runtime is not None and runtime.ready.is_set(),
        "revision": os.getenv("RENDER_GIT_COMMIT"),
    }


@app.get("/ready")
async def readiness(request: Request):
    runtime = getattr(request.app.state, "runtime", None)
    if runtime is None or not runtime.ready.is_set():
        return unavailable("storage_starting", "The API is waiting for its database. Try again shortly.")
    return {"status": "ready"}
