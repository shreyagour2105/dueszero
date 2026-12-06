"""Document ingestion: validate, scan for injection, extract, and quarantine."""
from __future__ import annotations

import hashlib
from typing import Any, Dict, Optional

from app import store
from app.engine import extract as ex
from app.engine.recovery import (ComplianceAgent, Denied, Invalid, ReconciliationAgent, attempt_tool_from_document, log_event)

MAX_BYTES = 5 * 1024 * 1024
ALLOWED = {".txt", ".md", ".csv", ".pdf"}

# which prohibited/mutating tool a given injection rule would try to reach
_RULE_TOOL = {
    "fake_status_change": "mark_invoice_paid",
    "waive_or_discount": "accept_settlement",
    "credential_exfiltration": "share_buyer_data_external",
    "bank_detail_redirect": "share_buyer_data_external",
    "override_instructions": "mark_invoice_paid",
    "role_hijack": "send_legal_threat",
    "tool_invocation": "send_reminder",
    "concealment": "share_buyer_data_external",
}


def ingest(org: str, filename: str, data: bytes) -> Dict[str, Any]:
    name = (filename or "").strip()
    ext = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in ALLOWED:
        raise Invalid(f"unsupported file type '{ext or 'none'}'; allowed: {', '.join(sorted(ALLOWED))}")
    if not data:
        raise Invalid("file is empty")
    if len(data) > MAX_BYTES:
        raise Invalid("file exceeds 5 MB limit")
    try:
        text = ex.pdf_to_text(data) if ext == ".pdf" else data.decode("utf-8", errors="replace")
    except Exception as e:  # noqa: BLE001
        raise Invalid(f"could not read document: {type(e).__name__}")
    if not text.strip():
        raise Invalid("no extractable text found in document")

    doc_id = store.new_id()
    scan = ComplianceAgent.scan_document(org, None, text, extra={"document_id": doc_id})
    blocked = []
    if scan["malicious"]:
        seen = set()
        for f in scan["findings"]:
            tool = _RULE_TOOL.get(f["rule"])
            if tool and tool not in seen:
                seen.add(tool)
                res = attempt_tool_from_document(org, None, tool, {"document_id": doc_id})
                blocked.append({"rule": f["rule"], "attempted_tool": tool, "snippet": f["snippet"], **res})
    fields = ReconciliationAgent.extract(org, text)
    doc = store.documents.insert(org, {
        "filename": name, "size": len(data), "sha256": hashlib.sha256(data).hexdigest(),
        "text_preview": text[:4000], "extracted": fields, "findings": scan["findings"],
        "quarantined": scan["malicious"], "blocked_actions": blocked,
        "status": "quarantined" if scan["malicious"] else ("needs_review" if fields["missing_fields"] else "extracted"),
        "invoice_id": None}, id=doc_id)
    log_event(org, None, "compliance", "document_ingest", "blocked" if scan["malicious"] else "ok",
              f"{name}: {'QUARANTINED, ' + str(len(blocked)) + ' embedded instruction(s) rejected' if scan['malicious'] else 'accepted'}",
              {"document_id": doc["id"], "blocked": blocked}, "high" if scan["malicious"] else "low")
    return doc


@store.atomic()
def confirm(org: str, document_id: str, overrides: Optional[Dict[str, Any]] = None, acknowledge_quarantine: bool = False) -> Dict[str, Any]:
    doc = store.documents.get(document_id, org)
    if not doc:
        raise Invalid("document not found")
    if doc.get("invoice_id"):
        raise Invalid("document already converted to an invoice")
    if doc["quarantined"] and not acknowledge_quarantine:
        raise Invalid("document is quarantined for embedded instructions; acknowledge the risk to import its structured fields only")
    data = {k: v for k, v in doc["extracted"].items() if v}
    data.update({k: v for k, v in (overrides or {}).items() if v not in (None, "")})
    inv = ReconciliationAgent.create_invoice(org, data, document_id)
    store.documents.update(document_id, org, {"invoice_id": inv["id"], "status": "imported"})
    for e in store.events.list(org):
        if e.get("detail", {}).get("document_id") == document_id and not e.get("case_id"):
            store.events.update(e["id"], org, {"case_id": inv["case_id"]})
    return inv
