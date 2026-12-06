"""DuesZero Backend - FastAPI Application Entry Point."""

import asyncio
from contextlib import asynccontextmanager, suppress
from urllib.parse import urlsplit

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from app import store
from app.api.v1 import auth, buyer_intelligence, cases, documents, health, invoices, ops, payments, watches
from app.core.config import settings
from app.engine.recovery import Denied, Invalid
from app.workflows import jobs
from app.workflows.recovery import run_scheduler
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
    store.init()
    jobs.recover_interrupted()
    worker = asyncio.create_task(jobs.run_worker())
    scheduler = asyncio.create_task(run_scheduler(settings.RECOVERY_INTERVAL_SECONDS, jobs.enqueue))
    try:
        yield
    finally:
        for task in (worker, scheduler):
            task.cancel()
        for task in (worker, scheduler):
            with suppress(asyncio.CancelledError):
                await task
        store.close()


app = FastAPI(
    title="DuesZero API",
    description="Autonomous accounts receivable recovery platform for Indian MSMEs",
    version=settings.APP_VERSION,
    lifespan=lifespan,
)

# CORS - configure allowlists in production
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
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
async def health_check():
    return {
        "status": "healthy",
        "service": "dueszero-backend",
        "version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
    }
