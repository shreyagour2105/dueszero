from typing import Optional

from fastapi import APIRouter, HTTPException

from pydantic import BaseModel, Field

from app import store
from app.engine import auth
from app.engine.recovery import Invalid, ReconciliationAgent, invoice_view

router = APIRouter(tags=["invoices"])


class InvoiceIn(BaseModel):
    invoice_number: str = Field(min_length=1, max_length=60)
    buyer_name: str = Field(min_length=1, max_length=160)
    buyer_email: Optional[str] = Field(default=None, max_length=200)
    buyer_domain: Optional[str] = Field(default=None, max_length=200)
    amount: str = Field(description="Decimal string in INR, e.g. '120000.00'")
    issue_date: str = Field(description="YYYY-MM-DD")
    due_date: str = Field(description="YYYY-MM-DD")


def expand(org: str, inv):
    v = invoice_view(inv)
    b = store.buyers.get(inv["buyer_id"], org) or {}
    v["buyer_name"] = b.get("name")
    v["buyer_verification"] = (b.get("verification") or {}).get("status")
    return v


@router.get("/invoices")
def list_invoices(status: Optional[str] = None, q: Optional[str] = None, user=auth.CurrentUser):
    rows = [expand(user["org_id"], i) for i in store.invoices.list(user["org_id"])]
    if status:
        rows = [r for r in rows if r["status"] == status]
    if q:
        rows = [r for r in rows if q.lower() in (r["invoice_number"] + " " + (r["buyer_name"] or "")).lower()]
    return {"items": list(reversed(rows)), "total": len(rows)}


@router.post("/invoices", status_code=201)
def create_invoice(body: InvoiceIn, user=auth.CurrentUser):
    try:
        inv = ReconciliationAgent.create_invoice(user["org_id"], body.model_dump())
    except Invalid as e:
        raise HTTPException(status_code=422, detail=str(e))
    return expand(user["org_id"], inv)


@router.get("/invoices/{invoice_id}")
def get_invoice(invoice_id: str, user=auth.CurrentUser):
    inv = store.invoices.get(invoice_id, user["org_id"])
    if not inv:
        raise HTTPException(status_code=404, detail="invoice not found")
    out = expand(user["org_id"], inv)
    out["payments"] = store.payments.list(user["org_id"], invoice_id=invoice_id)
    return out


@router.get("/buyers")
def list_buyers(user=auth.CurrentUser):
    return {"items": store.buyers.list(user["org_id"])}
