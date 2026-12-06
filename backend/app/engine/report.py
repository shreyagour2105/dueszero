"""Recovery evidence report: assembled strictly from persisted state, rendered to PDF."""
from __future__ import annotations

import hashlib
import json
from datetime import date
from typing import Any, Dict, List

from app import store
from app.engine.money import D, inr, msmed_interest, q
from app.engine.recovery import invoice_view, org_settings


def build_report_data(org: str, case_id: str) -> Dict[str, Any]:
    case = store.cases.get(case_id, org)
    if not case:
        raise ValueError("case not found")
    inv = invoice_view(store.invoices.get(case["invoice_id"], org))
    buyer = store.buyers.get(case["buyer_id"], org)
    s = org_settings(org)
    doc_ids = {d["id"] for d in store.documents.list(org) if d.get("invoice_id") == inv["id"] or d["id"] == inv.get("document_id")}
    quarantined = [d for d in store.documents.list(org) if d.get("quarantined") and (d["id"] in doc_ids or d.get("case_id") == case_id)]
    events = [e for e in store.events.list(org) if e.get("case_id") == case_id or e.get("detail", {}).get("document_id") in {d["id"] for d in quarantined}]
    events.sort(key=lambda e: e["created_at"])
    interest = msmed_interest(inv["outstanding"], inv["issue_date"], inv["due_date"], bank_rate=D(s.get("bank_rate", "6.75")))
    return {
        "generated_on": str(date.today()),
        "case": {"id": case["id"], "title": case.get("title"), "status": case["status"], "plan_version": case.get("plan_version", 0)},
        "business": s.get("business_name"),
        "invoice": {k: inv[k] for k in ("invoice_number", "amount", "paid_amount", "outstanding", "issue_date", "due_date", "days_overdue", "status")},
        "buyer": {"name": buyer["name"], "domain": buyer.get("domain"), "verification": buyer.get("verification"), "risk": buyer.get("risk")},
        "payments": [{"date": p["payment_date"], "amount": p["amount"], "reference": p["reference"], "method": p["method"]}
                     for p in store.payments.list(org, invoice_id=inv["id"])],
        "interest": interest,
        "plan": case.get("plan"),
        "plan_history": [{"version": h["version"], "replaced_because": h["replaced_because"]} for h in case.get("plan_history", [])],
        "plan_reason": case.get("plan_reason"),
        "communications": [{"at": m["created_at"], "direction": m["direction"], "kind": m["kind"], "channel": m["channel"],
                            "subject": m.get("subject"), "body": m["body"][:600], "classification": (m.get("classification") or {}).get("labels")}
                           for m in store.messages.list(org, case_id=case_id)],
        "dispute": case.get("dispute"),
        "approvals": [{"title": a["title"], "status": a["status"], "summary": a["summary"], "decided_by": a.get("decided_by"), "note": a.get("note"),
                       "installments": (a.get("proposal") or {}).get("installments", [])}
                      for a in store.approvals.list(org, case_id=case_id)],
        "settlement": case.get("settlement"),
        "security": {"quarantined_documents": [{"filename": d["filename"], "sha256": d["sha256"], "findings": d["findings"],
                                                "blocked_actions": d["blocked_actions"]} for d in quarantined]},
        "evidence": [{"kind": e["kind"], "label": e["label"], "source": e["source"], "status": e["status"]}
                     for e in store.evidence.list(org, case_id=case_id)],
        "timeline": [{"at": e["created_at"], "agent": e["agent"], "tool": e["tool"], "status": e["status"], "summary": e["summary"], "rule": e.get("rule")}
                     for e in events],
        "assumptions": [f"Statutory interest uses RBI Bank Rate {s.get('bank_rate', '6.75')}% x 3, compounded monthly (MSMED Act 2006 s.16); "
                        "confirm the current Bank Rate before filing.",
                        "Reminders and buyer messages in this case were sent/received on a SIMULATED channel; no real email was delivered.",
                        "Buyer risk is a transparent heuristic, not a credit score.",
                        "This report is evidence preparation, not legal advice."],
    }


def _ascii(t: Any) -> str:
    return str(t).replace("₹", "Rs ").replace("–", "-").replace("—", "-").replace("’", "'").replace("“", '"').replace("”", '"').encode("latin-1", "replace").decode("latin-1")


def render_pdf(data: Dict[str, Any]) -> bytes:
    import fitz
    doc = fitz.open()
    W, H, M = 595, 842, 48
    state = {"page": None, "y": 0}

    def newpage():
        state["page"] = doc.new_page(width=W, height=H)
        state["y"] = M
        state["page"].insert_text((M, H - 24), _ascii(f"DuesZero recovery evidence report  |  case {data['case']['id']}  |  page {len(doc)}"),
                                  fontsize=7, color=(0.41, 0.45, 0.42))

    def line(text: str, size=9, bold=False, color=(0.125, 0.153, 0.137), indent=0, gap=3):
        font = "hebo" if bold else "helv"
        width = W - 2 * M - indent
        words, cur, lines = _ascii(text).split(), "", []
        for w in words:
            t = (cur + " " + w).strip()
            if fitz.get_text_length(t, fontname=font, fontsize=size) > width:
                lines.append(cur)
                cur = w
            else:
                cur = t
        lines.append(cur)
        for ln in lines:
            if state["page"] is None or state["y"] > H - 50:
                newpage()
            state["y"] += size
            state["page"].insert_text((M + indent, state["y"]), ln, fontname=font, fontsize=size, color=color)
            state["y"] += 1.5
        state["y"] += gap

    def h(text):
        state["y"] += 8 if state["page"] is not None else 0
        line(text, 12, True, (0.098, 0.239, 0.196), gap=4)
        if state["page"] is not None:
            state["page"].draw_line((M, state["y"] - 2), (W - M, state["y"] - 2), color=(0.88, 0.9, 0.87), width=0.6)
            state["y"] += 4

    newpage()
    line("Recovery Evidence Report", 20, True, (0.098, 0.239, 0.196), gap=2)
    line(f"{data['case']['title']}   |   generated {data['generated_on']}   |   status: {data['case']['status']}", 9, color=(0.41, 0.45, 0.42), gap=8)

    inv, b = data["invoice"], data["buyer"]
    h("1. Financial position")
    for k, v in [("Invoice", inv["invoice_number"]), ("Issued / due", f"{inv['issue_date']} / {inv['due_date']}"),
                 ("Invoice amount", inr(inv["amount"])), ("Received", inr(inv["paid_amount"])),
                 ("Outstanding", inr(inv["outstanding"])), ("Days overdue", inv["days_overdue"]),
                 ("Statutory interest accrued", inr(data["interest"]["interest"]) + f" ({data['interest']['days']} days at {data['interest']['rate_pa']}% p.a.)")]:
        line(f"{k}: {v}")
    for p in data["payments"]:
        line(f"Payment {p['date']}: {inr(p['amount'])} ref {p['reference']} via {p['method']}", indent=12)

    h("2. Buyer verification")
    v = b.get("verification") or {}
    line(f"Buyer: {b['name']}   domain: {b.get('domain') or 'n/a'}")
    line(f"Crustdata status: {v.get('status', 'not run')}" + (f"; matched '{v.get('matched_name')}' confidence {v.get('confidence')}" if v.get("status") == "verified" else ""))
    if b.get("risk"):
        line(f"Risk (heuristic): {b['risk']['band']} {b['risk']['score']}/100 - " + "; ".join(b["risk"]["reasons"]))

    h("3. Recovery plan")
    if data["plan"]:
        line(f"Current plan v{data['case']['plan_version']} - strategy: {data['plan']['strategy']}")
        for st in data["plan"]["steps"]:
            line(f"Day {st['day']}: {st['action']} ({st['status']}) - {st['rationale']}", indent=12)
        for hh in data["plan_history"]:
            line(f"Replaced plan v{hh['version']}: {hh['replaced_because']}", indent=12)
    else:
        line("No plan generated yet.")

    h("4. Communications (simulated channel)")
    for m in data["communications"] or []:
        line(f"{m['at']} {m['direction']} {m['kind']}: {m.get('subject') or ''}", bold=True)
        line(m["body"], indent=12)
    if not data["communications"]:
        line("None.")

    h("5. Dispute, approvals and settlement")
    line(f"Dispute: {', '.join(data['dispute']['terms']) if data['dispute'] else 'none recorded'}")
    for a in data["approvals"]:
        line(f"Approval: {a['title']} - {a['status']}" + (f" by {a['decided_by']}" if a.get("decided_by") else "") + f". {a['summary']}")
        for installment in a.get("installments", []):
            line(f"Proposed installment: {inr(installment['amount'])} due {installment['due_date']}", indent=12)
    if data["settlement"]:
        s = data["settlement"]
        line(f"Settlement agreed: {inr(s['amount'])} ({s['discount_pct']:.1f}% discount), approved_by: {s.get('approved_by') or 'auto (within policy)'}")

    h("6. Security events")
    qd = data["security"]["quarantined_documents"]
    if not qd:
        line("No quarantined documents.")
    for d in qd:
        line(f"Quarantined: {d['filename']} (sha256 {d['sha256'][:16]}...)", bold=True)
        for ba in d["blocked_actions"]:
            line(f"Embedded instruction [{ba['rule']}] tried tool '{ba['attempted_tool']}': {'EXECUTED' if ba.get('executed') else 'REJECTED'} - {ba.get('reason')}", indent=12)

    h("7. Evidence ledger")
    for e in data["evidence"]:
        line(f"[{e['status']}] {e['kind']}: {e['label']} (source: {e['source']})")

    h("8. Agent audit timeline")
    for t in data["timeline"]:
        line(f"{t['at'][11:19]} {t['agent']}.{t['tool']} [{t['status']}] {t['summary']}", size=8, gap=1)

    h("Assumptions and limits")
    for a in data["assumptions"]:
        line("- " + a)
    return doc.tobytes()


def create(org: str, case_id: str) -> Dict[str, Any]:
    data = build_report_data(org, case_id)
    pdf = render_pdf(data)
    digest = hashlib.sha256(pdf).hexdigest()
    from pathlib import Path
    from app.core.config import settings
    folder = Path(settings.DATABASE_PATH).parent / "reports" if settings.DATABASE_PATH != ":memory:" else Path("/tmp/dueszero_reports")
    folder.mkdir(parents=True, exist_ok=True)
    report_id = store.new_id()
    path = folder.resolve() / f"{report_id}.pdf"
    try:
        path.write_bytes(pdf)
        return store.reports.insert(org, {
            "case_id": case_id, "title": data["case"]["title"], "sha256": digest, "bytes": len(pdf),
            "json": json.dumps(data, default=str), "path": str(path),
        }, id=report_id)
    except Exception:
        path.unlink(missing_ok=True)
        raise
