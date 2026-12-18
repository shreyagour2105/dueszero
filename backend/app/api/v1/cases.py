import hashlib
from datetime import date
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app import store
from app.engine import auth, report
from app.workflows import jobs
from app.engine.recovery import (CommunicationAgent, ComplianceAgent, Denied, Invalid, InvestigationAgent, NegotiationAgent,
                                 PlanningAgent, invoice_view, notify_n8n)

router = APIRouter(tags=["cases"])


def _case(user, case_id: str):
    c = store.cases.get(case_id, user["org_id"])
    if not c:
        raise HTTPException(status_code=404, detail="case not found")
    return c


def _guard(fn):
    try:
        return fn()
    except Invalid as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Denied as d:
        raise HTTPException(status_code=403, detail={"message": d.decision.reason, "rule": d.decision.rule,
                                                      "requires_approval": d.decision.requires_approval})


def _summary(org, c):
    inv = invoice_view(store.invoices.get(c["invoice_id"], org))
    b = store.buyers.get(c["buyer_id"], org)
    return {"id": c["id"], "title": c.get("title"), "status": c["status"], "invoice_number": inv["invoice_number"],
            "buyer_name": b["name"], "outstanding": inv["outstanding"], "days_overdue": inv["days_overdue"],
            "plan_version": c.get("plan_version", 0), "strategy": (c.get("plan") or {}).get("strategy"),
            "created_at": c["created_at"]}


@router.get("/cases")
def list_cases(user=auth.CurrentUser):
    org = user["org_id"]
    return {"items": [_summary(org, c) for c in reversed(store.cases.list(org))]}


@router.get("/cases/{case_id}")
@store.committed_reads()
def get_case(case_id: str, user=auth.CurrentUser):
    org = user["org_id"]
    c = _case(user, case_id)
    inv = invoice_view(store.invoices.get(c["invoice_id"], org))
    from app.engine.recovery import org_settings
    from app.engine.money import msmed_interest, D
    st = org_settings(org)
    interest = msmed_interest(inv["outstanding"], inv["issue_date"], inv["due_date"], bank_rate=D(st.get("bank_rate", "6.75")))
    return {"case": c, "invoice": inv, "buyer": store.buyers.get(c["buyer_id"], org), "interest": interest,
            "payments": store.payments.list(org, invoice_id=inv["id"]),
            "messages": store.messages.list(org, case_id=case_id),
            "approvals": store.approvals.list(org, case_id=case_id),
            "events": [e for e in store.events.list(org) if e.get("case_id") == case_id],
            "reports": [{k: v for k, v in r.items() if k not in ("json", "path")} for r in store.reports.list(org, case_id=case_id)]}


@router.get("/cases/{case_id}/graph")
@store.committed_reads()
def evidence_graph(case_id: str, user=auth.CurrentUser):
    org = user["org_id"]
    c = _case(user, case_id)
    ev = store.evidence.list(org, case_id=case_id)
    nodes = [{"id": e["id"], "kind": e["kind"], "label": e["label"], "source": e["source"], "status": e["status"], "data": e["data"]} for e in ev]
    edges = [{"from": e["id"], "to": l["to"], "relation": l["relation"]} for e in ev for l in e.get("links", [])]
    return {"nodes": nodes, "edges": edges}


@router.post("/cases/{case_id}/run", status_code=202)
def run_recovery(case_id: str, user=auth.CurrentUser):
    _case(user, case_id)
    return jobs.public(jobs.enqueue(user["org_id"], "case", case_id=case_id))


@router.post("/cases/{case_id}/investigate")
async def investigate(case_id: str, user=auth.CurrentUser):
    c = _case(user, case_id)
    try:
        return await InvestigationAgent.investigate(user["org_id"], c)
    except Denied as d:
        raise HTTPException(status_code=403, detail=d.decision.reason)


@router.post("/cases/{case_id}/plan")
def plan(case_id: str, user=auth.CurrentUser):
    c = _case(user, case_id)
    return _guard(lambda: PlanningAgent.build_plan(user["org_id"], c, "manual re-plan requested"))


class ReminderIn(BaseModel):
    tone: str = Field(default="courteous", pattern="^(courteous|firm)$")


@router.post("/cases/{case_id}/reminders", status_code=201)
async def reminder(case_id: str, body: ReminderIn, user=auth.CurrentUser):
    c = _case(user, case_id)
    msg = _guard(lambda: CommunicationAgent.send_reminder(user["org_id"], c, body.tone))
    from app.integrations import email
    msg = await email.deliver(user["org_id"], msg)
    if msg.get("delivery_status") in {"simulated", "accepted"}:
        await notify_n8n(user["org_id"], case_id, "reminder.sent", {"case_id": case_id, "simulated": msg["delivery_status"] == "simulated"})
    return msg


class BuyerMessageIn(BaseModel):
    text: str = Field(min_length=1, max_length=5000)


@router.post("/cases/{case_id}/buyer-messages", status_code=201)
async def buyer_message(case_id: str, body: BuyerMessageIn, user=auth.CurrentUser):
    """Simulate an inbound buyer reply. Disputes are opened and the plan adapted automatically."""
    org = user["org_id"]
    c = _case(user, case_id)
    try:
        res = await CommunicationAgent.receive_buyer_message_async(org, c, body.text)
    except Invalid as error:
        raise HTTPException(status_code=422, detail=str(error))
    cls = res["classification"]
    actions = []
    if cls["injection_findings"]:
        return {**res, "actions": actions}
    inv = store.invoices.get(c["invoice_id"], org)
    if "dispute" in cls["labels"] and inv["status"] != "disputed":
        _guard(lambda: NegotiationAgent.open_dispute(org, store.cases.get(case_id, org), cls))
        PlanningAgent.build_plan(org, store.cases.get(case_id, org), "buyer raised a dispute")
        await notify_n8n(org, case_id, "case.disputed", {"case_id": case_id})
        actions.append("dispute_opened_plan_adapted")
    if cls.get("settlement_requires_review"):
        return {**res, "actions": [*actions, "settlement_requires_review"]}
    if cls["offered_amount"] or cls["requested_discount_pct"]:
        try:
            ev = NegotiationAgent.evaluate(org, store.cases.get(case_id, org), offered_amount=cls["offered_amount"],
                                           discount_pct=None if cls["offered_amount"] else cls["requested_discount_pct"],
                                           rationale="Buyer offer in message")
        except Invalid as error:
            return {**res, "actions": [*actions, "settlement_requires_review"], "settlement_error": str(error)}
        if ev["decision"] == "approval_required":
            await notify_n8n(org, case_id, "approval.requested", {"case_id": case_id, "approval_id": ev["approval_id"]})
        actions.append(f"settlement_{ev['decision']}")
        res["settlement"] = ev
    res["actions"] = actions
    return res


class InstallmentIn(BaseModel):
    due_date: date
    amount: str = Field(max_length=40)


class SettlementIn(BaseModel):
    offered_amount: Optional[str] = None
    discount_pct: Optional[float] = Field(default=None, ge=0, lt=100)
    rationale: str = Field(default="", max_length=500)
    installments: list[InstallmentIn] | None = Field(default=None, min_length=2, max_length=12)


@router.post("/cases/{case_id}/settlements", status_code=201)
async def settlement(case_id: str, body: SettlementIn, user=auth.CurrentUser):
    c = _case(user, case_id)
    installments = [row.model_dump(mode="json") for row in body.installments] if body.installments else None
    res = _guard(lambda: NegotiationAgent.evaluate(user["org_id"], c, body.offered_amount, body.discount_pct,
                                                  body.rationale, installments=installments))
    if res["decision"] == "approval_required":
        await notify_n8n(user["org_id"], case_id, "approval.requested", {"case_id": case_id, "approval_id": res["approval_id"]})
    return res


@router.post("/cases/{case_id}/settlement/reconcile-legacy")
def reconcile_legacy_settlement(case_id: str, user=auth.CurrentUser):
    _case(user, case_id)
    if user["role"] != "owner":
        raise HTTPException(status_code=403, detail="workspace owner permission required")
    return _guard(lambda: NegotiationAgent.reconcile_legacy_settlement(user["org_id"], case_id, user["email"]))


@router.get("/approvals")
def approvals(status: Optional[str] = None, user=auth.CurrentUser):
    rows = store.approvals.list(user["org_id"])
    if status:
        rows = [r for r in rows if r["status"] == status]
    return {"items": list(reversed(rows))}


class DecisionIn(BaseModel):
    decision: str = Field(pattern="^(approve|reject)$")
    note: str = Field(default="", max_length=400)


@router.post("/approvals/{approval_id}/decision")
async def decide(approval_id: str, body: DecisionIn, user=auth.CurrentUser):
    if user["role"] != "owner":
        raise HTTPException(status_code=403, detail="workspace owner approval required")
    ap = _guard(lambda: NegotiationAgent.resolve_approval(user["org_id"], approval_id, body.decision, user["email"], body.note))
    await notify_n8n(user["org_id"], ap["case_id"], "approval.decided", {"approval_id": approval_id, "decision": body.decision})
    return ap


@router.get("/events")
def events(case_id: Optional[str] = None, limit: int = 200, user=auth.CurrentUser):
    rows = store.events.list(user["org_id"])
    if case_id:
        rows = [e for e in rows if e.get("case_id") == case_id]
    return {"items": list(reversed(rows))[: max(1, min(limit, 500))], "total": len(rows)}


@router.get("/messages")
def messages(user=auth.CurrentUser):
    return {"items": list(reversed(store.messages.list(user["org_id"])))}


@router.post("/cases/{case_id}/reports", status_code=201)
def make_report(case_id: str, user=auth.CurrentUser):
    _case(user, case_id)
    r = _guard(lambda: report.create(user["org_id"], case_id))
    return {k: v for k, v in r.items() if k not in ("json", "path")}


@router.get("/reports")
def list_reports(user=auth.CurrentUser):
    return {"items": [{k: v for k, v in r.items() if k not in ("json", "path")} for r in reversed(store.reports.list(user["org_id"]))]}


@router.get("/reports/{report_id}/download")
@store.committed_reads()
def download(report_id: str, user=auth.CurrentUser):
    r = store.reports.get(report_id, user["org_id"])
    if r is None:
        raise HTTPException(status_code=404, detail="report not found")
    pdf = store.get_pdf(report_id, user["org_id"])
    legacy_file = Path(r["path"]) if r.get("path") else None
    if pdf is None and legacy_file:
        try:
            pdf = legacy_file.read_bytes()
        except FileNotFoundError:
            pass
    if pdf is None:
        raise HTTPException(status_code=404, detail="PDF unavailable. Generate a new evidence report.")
    if hashlib.sha256(pdf).hexdigest() != r["sha256"]:
        raise HTTPException(status_code=500, detail="Evidence PDF integrity verification failed.")
    return Response(pdf, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="dueszero-evidence-{r["case_id"]}.pdf"',
    })


@router.get("/reports/{report_id}/data")
def report_data(report_id: str, user=auth.CurrentUser):
    import json
    r = store.reports.get(report_id, user["org_id"])
    if not r:
        raise HTTPException(status_code=404, detail="report not found")
    return json.loads(r["json"])
