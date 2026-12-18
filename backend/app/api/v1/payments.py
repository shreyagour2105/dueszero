from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app import store
from app.engine import auth
from app.engine.recovery import Denied, Invalid, ReconciliationAgent

router = APIRouter(tags=["payments"])


class PaymentIn(BaseModel):
    invoice_id: str
    amount: str = Field(description="Decimal string in INR")
    payment_date: Optional[str] = Field(default=None, description="YYYY-MM-DD, defaults to today")
    reference: str = Field(min_length=1, max_length=80)
    method: str = Field(default="bank_transfer", max_length=40)
    notes: Optional[str] = Field(default=None, max_length=300)


@router.get("/payments")
def list_payments(user=auth.CurrentUser):
    org = user["org_id"]
    invs = {i["id"]: i for i in store.invoices.list(org)}
    items = []
    for p in store.payments.list(org):
        p = dict(p)
        p["invoice_number"] = (invs.get(p["invoice_id"]) or {}).get("invoice_number")
        items.append(p)
    return {"items": list(reversed(items)), "total": len(items)}


@router.post("/payments", status_code=201)
def record_payment(body: PaymentIn, user=auth.CurrentUser):
    try:
        res = ReconciliationAgent.apply_payment(user["org_id"], body.invoice_id, body.amount, body.payment_date,
                                                body.reference, body.method, body.notes)
    except Invalid as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Denied as d:
        raise HTTPException(status_code=403, detail=d.decision.reason)
    return {"payment": res["payment"], "outstanding": res["outstanding"], "invoice_status": res["invoice"]["status"], "waived_amount": res["invoice"].get("waived_amount", "0.00")}
