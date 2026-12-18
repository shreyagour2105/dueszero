from typing import Any, Dict, Optional

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel

from app import store
from app.engine import auth, demo, documents as docs
from app.engine.recovery import Invalid

router = APIRouter(prefix="/documents", tags=["documents"])


class ConfirmIn(BaseModel):
    overrides: Optional[Dict[str, Any]] = None
    acknowledge_quarantine: bool = False


@router.get("")
def list_documents(user=auth.CurrentUser):
    items = [{k: v for k, v in d.items() if k != "text_preview"} for d in store.documents.list(user["org_id"])]
    return {"items": list(reversed(items))}


@router.post("", status_code=201)
async def upload(file: UploadFile = File(...), user=auth.CurrentUser):
    data = await file.read(docs.MAX_BYTES + 1)
    try:
        return await docs.ingest_async(user["org_id"], file.filename or "", data)
    except Invalid as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.get("/samples/{kind}")
def sample(kind: str, user=auth.CurrentUser):
    suffix = store.new_id()[:6].upper()
    if kind == "clean":
        return {"filename": f"sample-invoice-{suffix}.txt", "text": demo.sample_invoice_text(suffix)}
    if kind == "malicious":
        return {"filename": f"sample-injected-{suffix}.txt", "text": demo.sample_malicious_text(suffix)}
    raise HTTPException(status_code=404, detail="unknown sample")


@router.get("/{document_id}")
def get_document(document_id: str, user=auth.CurrentUser):
    d = store.documents.get(document_id, user["org_id"])
    if not d:
        raise HTTPException(status_code=404, detail="document not found")
    return d


@router.post("/{document_id}/confirm", status_code=201)
def confirm(document_id: str, body: ConfirmIn, user=auth.CurrentUser):
    try:
        return docs.confirm(user["org_id"], document_id, body.overrides, body.acknowledge_quarantine)
    except Invalid as e:
        raise HTTPException(status_code=422, detail=str(e))
