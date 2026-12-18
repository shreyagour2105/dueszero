import os
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from shutil import which
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import store
from app.core.config import settings
from app.engine import auth, evals
from app.engine.money import D, q
from app.engine.recovery import invoice_view, notify_n8n, org_settings
from app.engine.security import TOOLS
from app.integrations import n8n, email
from app.integrations.crustdata import get_crustdata_client
from app.integrations.olostep import OlostepClient
from app.workflows import jobs, supervisor

router = APIRouter(tags=["operations"])


class SignedRecoveryEvent(BaseModel):
    signed: str = Field(max_length=16384)


@router.post("/integrations/n8n/receipts/{event}", include_in_schema=False)
def n8n_receipt(event: str, body: SignedRecoveryEvent,
                x_dueszero_signature: str = Header(default="")):
    status, acknowledgment = n8n.accept(event, body.signed, x_dueszero_signature)
    return JSONResponse(status_code=status, content=acknowledgment)


@router.get("/dashboard")
@store.committed_reads()
def dashboard(user=auth.CurrentUser):
    org = user["org_id"]
    invs = [invoice_view(i) for i in store.invoices.list(org)]
    payments = store.payments.list(org, status="confirmed")
    total = sum((D(i["amount"]) for i in invs), Decimal(0))
    recovered = sum((D(p["amount"]) for p in payments), Decimal(0))
    waived = sum((D(i["waived_amount"]) for i in invs), Decimal(0))
    outstanding = sum((D(i["outstanding"]) for i in invs), Decimal(0))
    overdue = sum((D(i["outstanding"]) for i in invs if i["days_overdue"] > 0 and i["status"] != "disputed"), Decimal(0))
    disputed = sum((D(i["outstanding"]) for i in invs if i["status"] == "disputed"), Decimal(0))
    buckets = {"current": Decimal(0), "1_30": Decimal(0), "31_60": Decimal(0), "61_90": Decimal(0), "90_plus": Decimal(0)}
    for i in invs:
        o, d = D(i["outstanding"]), i["days_overdue"]
        if o <= 0:
            continue
        k = "current" if d == 0 else "1_30" if d <= 30 else "31_60" if d <= 60 else "61_90" if d <= 90 else "90_plus"
        buckets[k] += o
    by_day = defaultdict(Decimal)
    for p in payments:
        by_day[p["payment_date"]] += D(p["amount"])
    status_counts = defaultdict(int)
    for c in store.cases.list(org):
        status_counts[c["status"]] += 1
    return {
        "empty": not invs,
        "totals": {"invoiced": str(q(total)), "recovered": str(q(recovered)), "waived": str(q(waived)), "outstanding": str(q(outstanding)),
                   "overdue": str(q(overdue)), "disputed": str(q(disputed))},
        "counts": {"invoices": len(invs), "cases": len(store.cases.list(org)),
                   "pending_approvals": len(store.approvals.list(org, status="pending")),
                   "blocked_actions": len([e for e in store.events.list(org) if e["status"] == "blocked"])},
        "aging": {k: str(q(v)) for k, v in buckets.items()},
        "recoveries": [{"date": k, "amount": str(q(v))} for k, v in sorted(by_day.items())],
        "cases_by_status": dict(status_counts),
        "recent_events": list(reversed(store.events.list(org)))[:8],
    }


class AutomationIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    event: str = Field(pattern="^(reminder.sent|case.disputed|approval.requested|approval.decided)$")
    enabled: bool = True


@router.get("/automations")
def automations(user=auth.CurrentUser):
    return {"items": store.automations.list(user["org_id"]), "n8n_configured": n8n.configured(),
            "events": ["reminder.sent", "case.disputed", "approval.requested", "approval.decided"]}


@router.post("/automations", status_code=201)
def create_automation(body: AutomationIn, user=auth.CurrentUser):
    return store.automations.insert(user["org_id"], {**body.model_dump(), "runs": 0, "last_run": None, "last_status": None})


@router.patch("/automations/{aid}")
def toggle_automation(aid: str, enabled: bool, user=auth.CurrentUser):
    a = store.automations.update(aid, user["org_id"], {"enabled": enabled})
    if not a:
        raise HTTPException(status_code=404, detail="automation not found")
    return a


@router.delete("/automations/{aid}", status_code=204)
def delete_automation(aid: str, user=auth.CurrentUser):
    if not store.automations.delete(aid, user["org_id"]):
        raise HTTPException(status_code=404, detail="automation not found")


@router.post("/automations/{aid}/test")
async def test_automation(aid: str, user=auth.CurrentUser):
    a = store.automations.get(aid, user["org_id"])
    if not a:
        raise HTTPException(status_code=404, detail="automation not found")
    return await notify_n8n(user["org_id"], None, a["event"], {"test": True}, automation_id=aid)


@router.get("/integrations")
def integrations(user=auth.CurrentUser):
    log = store.events.list(user["org_id"])
    def last(tool):
        rows = [e for e in log if e["tool"] == tool]
        return rows[-1] if rows else None
    def card(name, key, configured, tool, purpose, verified=lambda event: True):
        le = last(tool)
        status = "unavailable" if not configured else "configured"
        if configured and le and le["status"] == "ok" and verified(le):
            status = "verified"
        return {"name": name, "key": key, "configured": configured, "purpose": purpose, "status": status,
                "last_call": {"at": le["created_at"], "status": le["status"], "summary": le["summary"]} if le else None}
    return {"items": [
        card("Crustdata", "crustdata", get_crustdata_client().configured, "crustdata_company_enrich", "Buyer company verification and intelligence"),
        card("Olostep", "olostep", OlostepClient().configured, "olostep_scrape", "Public business evidence retrieval"),
        card("n8n", "n8n", n8n.configured(), "n8n_trigger", "Signed recovery webhooks. Verification requires a matching receipt.",
             lambda event: (event.get("detail") or {}).get("ok") is True),
        card("Resend", "resend", email.configured(), "deliver_reminder", "Opt-in real reminder delivery. Verified means provider acceptance, not inbox delivery."),
        card("Recovery supervisor", "supervisor", supervisor.mode() == "llm_supervised", "choose_recovery_action",
             "Verification requires a validated model tool call in this workspace.",
             lambda event: (event.get("detail") or {}).get("model") == settings.LANGGRAPH_MODEL),
        {"name": "Keploy", "key": "keploy", "configured": bool(which("keploy")), "status": "configured" if which("keploy") else "unavailable",
         "purpose": "API test capture and replay (run from CLI; see keploy/README.md)", "last_call": None},
    ], "email_status": "live_enabled" if org_settings(user["org_id"]).get("live_email_enabled") and email.configured() else "simulated", "storage_backend": settings.DATABASE_BACKEND,
            "deployment_revision": os.getenv("RENDER_GIT_COMMIT")}


class SettingsIn(BaseModel):
    business_name: Optional[str] = Field(default=None, max_length=120)
    reminders_authorised: Optional[bool] = None
    live_email_enabled: Optional[bool] = None
    autonomous_recovery_enabled: Optional[bool] = None
    max_auto_discount_pct: Optional[float] = Field(default=None, ge=0, le=100)
    bank_rate: Optional[str] = None


@router.get("/settings")
def get_settings(user=auth.CurrentUser):
    s = org_settings(user["org_id"])
    return {
        **{k: s.get(k) for k in ("business_name", "reminders_authorised", "max_auto_discount_pct", "bank_rate", "timezone")},
        "autonomous_recovery_enabled": s.get("autonomous_recovery_enabled", False),
        "live_email_enabled": s.get("live_email_enabled", False),
    }


@router.put("/settings")
def put_settings(body: SettingsIn, user=auth.CurrentUser):
    if user["role"] != "owner":
        raise HTTPException(status_code=403, detail="workspace owner permission required")
    s = org_settings(user["org_id"])
    patch = {k: v for k, v in body.model_dump().items() if v is not None}
    if patch.get("live_email_enabled") and not email.configured():
        raise HTTPException(status_code=422, detail="Configure Resend API key and verified sender before enabling real email")
    if "bank_rate" in patch:
        try:
            if not (Decimal("0") < D(patch["bank_rate"]) < Decimal("20")):
                raise ValueError
        except Exception:
            raise HTTPException(status_code=422, detail="bank_rate must be a percentage between 0 and 20")
    store.settings_t.update(s["id"], user["org_id"], patch)
    return get_settings(user)


@router.get("/agents")
def agents(user=auth.CurrentUser):
    ev = store.events.list(user["org_id"])
    from app.workflows.supervisor import mode

    names = ["reconciliation", "investigation", "planning", "communication", "negotiation", "compliance", "supervisor"]
    out = []
    for n in names:
        mine = [e for e in ev if e["agent"] == n]
        out.append({"name": n, "tools": [{"name": t.name, "risk": t.risk, "mutates": t.mutates, "description": t.description}
                                         for t in TOOLS.values() if t.agent == n],
                    "calls": len(mine), "ok": len([e for e in mine if e["status"] == "ok"]),
                    "blocked": len([e for e in mine if e["status"] == "blocked"]),
                    "needs_approval": len([e for e in mine if e["status"] == "needs_approval"]),
                    "errors": len([e for e in mine if e["status"] == "error"])})
    label = {"deterministic": "Deterministic LangGraph", "llm_supervised": "LLM-supervised LangGraph",
             "deterministic_fallback": "Deterministic fallback (model configuration incomplete)"}
    current = mode()
    description = label[current]
    if settings.RECOVERY_MODEL_REQUIRED and current != "llm_supervised":
        description = "Required model unavailable (recovery blocked)"
    return {"items": out, "mode": description}


@router.post("/evaluations/run")
def run_evals(user=auth.CurrentUser):
    res = evals.run_all()
    rec = store.eval_runs.insert(user["org_id"], {"passed": res["passed"], "total": res["total"], "suites": res["suites"]})
    return rec


@router.get("/evaluations")
def eval_history(user=auth.CurrentUser):
    return {"items": list(reversed(store.eval_runs.list(user["org_id"])))[:10]}


class DemoIn(BaseModel):
    mode: Literal["synthetic", "live"] = "synthetic"
    buyer_domain: str = Field(default="", max_length=120, pattern=r"^[a-z0-9.\-]*$")


@router.post("/demo/run", status_code=202)
def run_demo(body: DemoIn, user=auth.CurrentUser):
    return jobs.public(jobs.enqueue(user["org_id"], "demo", user_email=user["email"],
                                    buyer_domain=body.buyer_domain.strip().lower() if body.mode == "live" else "",
                                    mode=body.mode))


@router.get("/recovery/jobs/{job_id}")
def recovery_job(job_id: str, response: Response, claims=Depends(auth.current_claims)):
    response.headers["Cache-Control"] = "no-store"
    authenticated, job = store.poll_job(claims["sub"], claims["org"], job_id)
    if not authenticated:
        raise HTTPException(status_code=401, detail="user no longer exists")
    if job is None:
        raise HTTPException(status_code=404, detail="Recovery job not found")
    return jobs.public(job)
