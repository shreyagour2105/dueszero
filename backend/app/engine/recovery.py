"""The six recovery agents and the tool runtime they execute through.

Every capability is a registered tool. Calls go through `run_tool`, which asks the
deterministic policy engine for a verdict, executes only if allowed, and writes an
audit event either way (ok / blocked / needs_approval / error). No agent output is
hardcoded: balances, interest, buyer verification and plans are computed from stored
state and live integration responses.
"""
from __future__ import annotations

import asyncio
import re
from urllib.parse import urlsplit
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Awaitable, Callable, Dict, List, Optional

from app import store
from app.core.config import settings
from app.engine import extract as ex
from app.engine.money import D, inr, msmed_interest, parse_date, q
from app.engine.security import (PolicyContext, TOOLS, authorize, is_malicious, redact, scan_for_injection)
from app.integrations import n8n
from app.integrations.crustdata import get_crustdata_client
from app.integrations.olostep import OlostepClient


class Denied(Exception):
    def __init__(self, decision, tool: str):
        super().__init__(decision.reason)
        self.decision = decision
        self.tool = tool


class Invalid(ValueError):
    pass


# ---------------------------------------------------------------- runtime
def _redact_obj(o: Any) -> Any:
    if isinstance(o, str):
        return redact(o)
    if isinstance(o, dict):
        return {k: _redact_obj(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_redact_obj(v) for v in o]
    return o


def log_event(org: str, case_id: Optional[str], agent: str, tool: str, status: str, summary: str,
              detail: Optional[Dict[str, Any]] = None, risk: str = "low", rule: str = "") -> Dict[str, Any]:
    return store.events.insert(org, {
        "case_id": case_id, "agent": agent, "tool": tool, "status": status,
        "summary": redact(summary), "detail": _redact_obj(detail or {}), "risk": risk, "rule": rule,
    })


def org_settings(org: str) -> Dict[str, Any]:
    rows = store.settings_t.list(org)
    if rows:
        return rows[0]
    return store.settings_t.insert(org, {"reminders_authorised": True,
                                         "max_auto_discount_pct": settings.POLICY_MAX_AUTO_DISCOUNT_PCT,
                                         "bank_rate": "6.75", "business_name": "Demo MSME", "timezone": "Asia/Kolkata"})


def policy_ctx(org: str, invoice: Optional[Dict[str, Any]] = None, origin: str = "agent",
               discount_pct: Optional[float] = None, has_installments: bool = False) -> PolicyContext:
    s = org_settings(org)
    recent = 0
    if invoice:
        cutoff = (date.today() - timedelta(days=14)).isoformat()
        recent = len([m for m in store.messages.list(org, invoice_id=invoice["id"])
                      if m.get("direction") == "outbound" and m.get("kind") == "reminder" and m["created_at"][:10] >= cutoff])
    return PolicyContext(origin=origin, reminders_authorised=bool(s.get("reminders_authorised", True)),
                         max_auto_discount_pct=float(s.get("max_auto_discount_pct", 5.0)),
                         reminders_in_last_14d=recent,
                         invoice_disputed=bool(invoice and invoice.get("status") == "disputed"),
                         discount_pct=discount_pct, has_installments=has_installments)


def run_tool(org: str, case_id: Optional[str], tool: str, ctx: PolicyContext, fn: Callable[[], Any],
             summarise: Callable[[Any], str], detail: Optional[Callable[[Any], Dict[str, Any]]] = None) -> Any:
    spec = TOOLS[tool]
    d = authorize(tool, ctx)
    if not d.allowed:
        status = "needs_approval" if d.requires_approval else "blocked"
        log_event(org, case_id, spec.agent, tool, status, d.reason, {"origin": ctx.origin, **ctx.extra}, d.risk, d.rule)
        raise Denied(d, tool)
    try:
        out = fn()
    except Exception as e:  # noqa: BLE001
        log_event(org, case_id, spec.agent, tool, "error", f"{type(e).__name__}: {e}", {}, spec.risk)
        raise
    log_event(org, case_id, spec.agent, tool, "ok", summarise(out), detail(out) if detail else {}, spec.risk, d.rule)
    return out


async def arun_tool(org: str, case_id: Optional[str], tool: str, ctx: PolicyContext,
                    fn: Callable[[], Awaitable[Any]], summarise: Callable[[Any], str],
                    detail: Optional[Callable[[Any], Dict[str, Any]]] = None) -> Any:
    spec = TOOLS[tool]
    d = authorize(tool, ctx)
    if not d.allowed:
        log_event(org, case_id, spec.agent, tool, "blocked", d.reason, {}, d.risk, d.rule)
        raise Denied(d, tool)
    try:
        out = await fn()
    except Exception as e:  # noqa: BLE001
        log_event(org, case_id, spec.agent, tool, "error", redact(f"{type(e).__name__}: {e}")[:300], {}, spec.risk)
        raise
    log_event(org, case_id, spec.agent, tool, "ok", summarise(out), detail(out) if detail else {}, spec.risk, d.rule)
    return out


def add_evidence(org: str, case_id: str, kind: str, label: str, source: str, data: Optional[Dict[str, Any]] = None,
                 links: Optional[List[Dict[str, str]]] = None, status: str = "verified") -> Dict[str, Any]:
    return store.evidence.insert(org, {"case_id": case_id, "kind": kind, "label": label, "source": source,
                                       "status": status, "data": _redact_obj(data or {}), "links": links or []})


def _invoice_evidence(org: str, case_id: str) -> Optional[Dict[str, Any]]:
    return next((e for e in store.evidence.list(org, case_id=case_id) if e["kind"] == "invoice"), None)


# ---------------------------------------------------------------- helpers
def invoice_view(inv: Dict[str, Any]) -> Dict[str, Any]:
    out = max(Decimal(0), D(inv["amount"]) - D(inv.get("paid_amount", "0")) - D(inv.get("waived_amount", "0")))
    if inv["status"] in ("paid", "cancelled"):
        out = Decimal(0)
    due = parse_date(inv["due_date"])
    v = dict(inv)
    v["outstanding"] = str(q(out))
    v["waived_amount"] = str(q(D(inv.get("waived_amount", "0"))))
    if inv.get("settlement_target_paid") is not None:
        v["settlement_remaining"] = str(q(max(Decimal(0), D(inv["settlement_target_paid"]) - D(inv.get("paid_amount", "0")))))
    v["days_overdue"] = max((date.today() - due).days, 0) if out > 0 else 0
    return v


def balance(inv: Dict[str, Any]) -> Decimal:
    return q(D(invoice_view(inv)["outstanding"]))


# ================================================================ 1. Compliance agent
class ComplianceAgent:
    name = "compliance"

    @staticmethod
    def scan_document(org: str, case_id: Optional[str], text: str, origin: str = "document", extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        def go():
            findings = scan_for_injection(text)
            return {"findings": findings, "malicious": is_malicious(findings)}
        return run_tool(org, case_id, "scan_document", PolicyContext(origin=origin, extra=extra or {}), go,
                        lambda r: (f"Quarantined: {len(r['findings'])} injection indicator(s) found" if r["malicious"]
                                   else "No injection indicators found"),
                        lambda r: {"findings": r["findings"], **(extra or {})})

    @staticmethod
    def statutory_interest(org: str, case: Dict[str, Any], inv: Dict[str, Any]) -> Dict[str, Any]:
        s = org_settings(org)
        return run_tool(org, case["id"], "msmed_interest", PolicyContext(),
                        lambda: msmed_interest(balance(inv), inv["issue_date"], inv["due_date"], bank_rate=D(s.get("bank_rate", "6.75"))),
                        lambda r: (f"Statutory interest {inr(r['interest'])} over {r['days']} days at {r['rate_pa']}% p.a."
                                   if r["eligible"] else "No statutory interest accrued yet"),
                        lambda r: r)


# ================================================================ 2. Reconciliation agent
class ReconciliationAgent:
    name = "reconciliation"

    @staticmethod
    def extract(org: str, text: str, model_fields=None) -> Dict[str, Any]:
        def extract_fields():
            fields = ex.extract_invoice_fields(text)
            if model_fields is not None:
                # Where parsers disagree, leave the value for explicit confirmation.
                for key, value in model_fields.items():
                    if value is None:
                        continue
                    local = fields.get(key)
                    if key in {"amount", "tax_amount"} and local is not None:
                        same = D(local) == D(value)
                    else:
                        same = local is None or str(local).strip().casefold() == str(value).strip().casefold()
                    fields[key] = value if same else None
                required = ["invoice_number", "issue_date", "due_date", "buyer_name", "amount"]
                fields["missing_fields"] = [k for k in required if not fields.get(k)]
                fields["confidence"] = round(1 - len(fields["missing_fields"]) / len(required), 2)
                fields["extraction_mode"] = "llm_supervised"
            return fields
        return run_tool(org, None, "extract_invoice_fields", PolicyContext(), extract_fields,
                        lambda r: f"Extracted {5 - len(r['missing_fields'])}/5 required fields (confidence {r['confidence']})",
                        lambda r: dict(r))

    @staticmethod
    @store.atomic()
    def create_invoice(org: str, data: Dict[str, Any], document_id: Optional[str] = None) -> Dict[str, Any]:
        """Validate and persist buyer + invoice + case. Raises Invalid on bad input."""
        errs = []
        amount = issue = due = None
        try:
            amount = q(D(data.get("amount")))
            if amount <= 0:
                errs.append("amount must be positive")
        except Exception:  # noqa: BLE001
            errs.append("amount is not a valid number")
        try:
            issue, due = parse_date(data.get("issue_date")), parse_date(data.get("due_date"))
            if due < issue:
                errs.append("due_date cannot be before issue_date")
        except Exception:  # noqa: BLE001
            errs.append("issue_date/due_date must be ISO dates (YYYY-MM-DD)")
        if not (data.get("invoice_number") or "").strip():
            errs.append("invoice_number is required")
        if not (data.get("buyer_name") or "").strip():
            errs.append("buyer_name is required")
        if errs:
            raise Invalid("; ".join(errs))
        num = data["invoice_number"].strip()
        if any(i["invoice_number"] == num for i in store.invoices.list(org)):
            raise Invalid(f"invoice_number {num} already exists")
        buyer = next((b for b in store.buyers.list(org) if b["name"].lower() == data["buyer_name"].strip().lower()), None)
        if not buyer:
            buyer = store.buyers.insert(org, {"name": data["buyer_name"].strip(), "email": data.get("buyer_email"),
                                              "email_confirmed": bool(data.get("buyer_email_confirmed")) or bool(data.get("buyer_email") and not document_id),
                                              "domain": (data.get("buyer_domain") or "").strip().lower() or None,
                                              "gstin": data.get("buyer_gstin"), "verification": None})
        elif data.get("buyer_email") and not document_id:
            if buyer.get("email") and buyer["email"].casefold() != data["buyer_email"].casefold():
                raise Invalid("buyer already has a different email; verify the existing buyer record")
            buyer = store.buyers.update(buyer["id"], org, {"email": data["buyer_email"], "email_confirmed": True})
        inv = store.invoices.insert(org, {"buyer_id": buyer["id"], "invoice_number": num, "amount": str(amount),
                                          "paid_amount": "0.00", "waived_amount": "0.00", "currency": "INR", "issue_date": str(issue), "due_date": str(due),
                                          "status": "open", "document_id": document_id,
                                          "tax_amount": str(q(D(data["tax_amount"]))) if data.get("tax_amount") else None})
        case = store.cases.insert(org, {"invoice_id": inv["id"], "buyer_id": buyer["id"], "status": "open",
                                        "plan": None, "plan_version": 0, "title": f"{buyer['name']} / {num}"})
        store.invoices.update(inv["id"], org, {"case_id": case["id"]})
        e1 = add_evidence(org, case["id"], "invoice", f"Invoice {num}", "invoice_record",
                          {"amount": str(amount), "due_date": str(due)})
        if document_id:
            add_evidence(org, case["id"], "document", "Source document", "upload", {"document_id": document_id},
                         [{"to": e1["id"], "relation": "evidences"}])
        log_event(org, case["id"], "reconciliation", "create_invoice", "ok",
                  f"Invoice {num} for {inr(amount)} recorded; case opened", {"invoice_id": inv["id"]})
        return store.invoices.get(inv["id"], org)

    @staticmethod
    @store.serialized()
    def apply_payment(org: str, invoice_id: str, amount: Any, payment_date: Any, reference: str,
                      method: str = "bank_transfer", notes: Optional[str] = None, origin: str = "user") -> Dict[str, Any]:
        inv = store.invoices.get(invoice_id, org)
        if not inv:
            raise Invalid("invoice not found")
        case_id = inv.get("case_id")
        try:
            amt = q(D(amount))
        except Exception:  # noqa: BLE001
            raise Invalid("amount is not a valid number")
        if amt <= 0:
            raise Invalid("amount must be positive")
        if not (reference or "").strip():
            raise Invalid("reference is required")
        try:
            pdate = parse_date(payment_date or date.today())
        except Exception:  # noqa: BLE001
            raise Invalid("payment_date must be an ISO date")
        if pdate > date.today():
            raise Invalid("payment_date cannot be in the future")
        if inv["status"] in ("paid", "cancelled"):
            raise Invalid(f"invoice is already {inv['status']}")
        dup = [p for p in store.payments.list(org, invoice_id=invoice_id)
               if p["reference"].lower() == reference.strip().lower()]
        if dup:
            log_event(org, case_id, "reconciliation", "record_payment", "blocked",
                      f"Duplicate payment reference {reference} rejected", {"reference": reference}, "moderate", "duplicate_payment")
            raise Invalid(f"duplicate payment reference {reference}")
        out = balance(inv)
        case = store.cases.get(case_id, org) if case_id else None
        target = inv.get("settlement_target_paid")
        if case and case.get("settlement") and target is None:
            # Older agreements lack a reliable paid-at-acceptance snapshot.
            # Never infer a waiver from a mutable historical balance.
            raise Invalid("Legacy settlement requires owner reconciliation before recording another payment")
        if target is not None:
            out = min(out, q(D(target) - D(inv["paid_amount"])))
        if amt > out:
            log_event(org, case_id, "reconciliation", "record_payment", "blocked",
                      f"Overpayment: {inr(amt)} exceeds outstanding {inr(out)}", {}, "moderate", "overpayment")
            raise Invalid(f"payment {inr(amt)} exceeds outstanding balance {inr(out)}")

        @store.atomic()
        def go():
            pay = store.payments.insert(org, {"invoice_id": invoice_id, "buyer_id": inv["buyer_id"], "amount": str(amt),
                                              "payment_date": str(pdate), "reference": reference.strip(), "method": method,
                                              "notes": notes, "status": "confirmed"})
            new_paid = q(D(inv["paid_amount"]) + amt)
            waived = D(inv.get("waived_amount", "0"))
            if target is not None and new_paid == D(target):
                waived = q(D(inv["amount"]) - new_paid)
                status = "paid"
            elif new_paid + waived >= D(inv["amount"]):
                status = "paid"
            elif inv["status"] == "disputed":
                status = "disputed"
            else:
                status = "partially_paid"
            updated = store.invoices.update(invoice_id, org, {"paid_amount": str(new_paid), "waived_amount": str(waived), "status": status})
            if case_id and status == "paid":
                patch = {"status": "closed"}
                if target is not None and case and case.get("settlement"):
                    patch["settlement"] = {**case["settlement"], "fulfilled_at": store.now(), "waived_amount": str(waived)}
                    if waived > 0:
                        add_evidence(org, case_id, "settlement_waiver", f"Agreed waiver {inr(waived)}", "bank_reconciliation",
                                     {"waived_amount": str(waived), "payment_id": pay["id"]})
                        log_event(org, case_id, "reconciliation", "settlement_fulfilled", "ok",
                                  f"Agreed settlement fully paid; {inr(waived)} waived, not counted as cash received.",
                                  {"waived_amount": str(waived), "payment_id": pay["id"]})
                store.cases.update(case_id, org, patch)
            return {"payment": pay, "invoice": updated, "outstanding": str(balance(updated))}
        res = run_tool(org, case_id, "record_payment", policy_ctx(org, inv, origin=origin), go,
                       lambda r: f"Matched {inr(amt)} (ref {reference}) to invoice {inv['invoice_number']}; outstanding now {inr(r['outstanding'])}",
                       lambda r: {"payment_id": r["payment"]["id"], "outstanding": r["outstanding"]})
        if case_id:
            inv_ev = _invoice_evidence(org, case_id)
            add_evidence(org, case_id, "payment", f"Payment {inr(amt)}", "bank_reconciliation",
                         {"reference": reference, "date": str(pdate), "amount": str(amt)},
                         [{"to": inv_ev["id"], "relation": "reduces"}] if inv_ev else [])
        return res


# ================================================================ 3. Investigation agent
class InvestigationAgent:
    name = "investigation"

    @staticmethod
    async def investigate(org: str, case: Dict[str, Any]) -> Dict[str, Any]:
        buyer = store.buyers.get(case["buyer_id"], org)
        inv_ev = _invoice_evidence(org, case["id"])
        links = [{"to": inv_ev["id"], "relation": "about"}] if inv_ev else []
        result: Dict[str, Any] = {"crustdata": None, "olostep": None, "risk": None}
        cd, ol = get_crustdata_client(), OlostepClient()
        async def verify_company():
            website = None
            # --- Crustdata: company verification
            if not cd.configured:
                log_event(org, case["id"], "investigation", "crustdata_company_enrich", "blocked",
                          "Crustdata not configured (CRUSTDATA_API_KEY missing)", {}, "low", "integration_unconfigured")
                result["crustdata"] = {"status": "not_configured"}
            else:
                try:
                    r = await arun_tool(org, case["id"], "crustdata_company_enrich", PolicyContext(),
                                        lambda: cd.enrich_company(domain=buyer.get("domain"), name=None if buyer.get("domain") else buyer["name"]),
                                        lambda r: "Crustdata lookup completed",
                                        lambda r: {"credits_used": r.get("credits_used")})
                    matches = (r["data"][0].get("matches") if r["data"] else []) or []
                    if matches:
                        cdata = matches[0]["company_data"]
                        bi = cdata.get("basic_info", {})
                        website = bi.get("website")
                        verification = {"status": "verified", "matched_name": bi.get("name"), "domain": bi.get("primary_domain"),
                                        "confidence": matches[0].get("confidence_score"), "website": website,
                                        "linkedin": bi.get("professional_network_url"),
                                        "year_founded": bi.get("year_founded"),
                                        "employee_count": bi.get("employee_count_range") or bi.get("employee_count"),
                                        "description": (bi.get("description") or "")[:300]}
                        result["crustdata"] = verification
                        store.buyers.update(buyer["id"], org, {"verification": verification,
                                                               "domain": buyer.get("domain") or bi.get("primary_domain")})
                        add_evidence(org, case["id"], "company_verification", f"Crustdata: {bi.get('name')}", "crustdata",
                                     verification, links, "verified")
                        log_event(org, case["id"], "investigation", "crustdata_company_enrich", "ok",
                                  f"Buyer matched to '{bi.get('name')}' ({bi.get('primary_domain')}) confidence {matches[0].get('confidence_score')}",
                                  {"matched": True}, "low")
                    else:
                        result["crustdata"] = {"status": "no_match"}
                        store.buyers.update(buyer["id"], org, {"verification": {"status": "no_match"}})
                        add_evidence(org, case["id"], "company_verification", "Crustdata: no match", "crustdata",
                                     {"queried": buyer.get("domain") or buyer["name"]}, links, "unverified")
                except Denied:
                    raise
                except Exception as e:  # noqa: BLE001
                    result["crustdata"] = {"status": "error", "error": redact(str(e))[:200]}

            return website

        async def scrape_evidence(target):
            if not ol.configured:
                log_event(org, case["id"], "investigation", "olostep_scrape", "blocked",
                          "Olostep not configured (OLOSTEP_API_KEY missing); public evidence retrieval skipped", {}, "low",
                          "integration_unconfigured")
                result["olostep"] = {"status": "not_configured"}
            elif not target:
                result["olostep"] = {"status": "no_target"}
            else:
                try:
                    r = await arun_tool(
                        org, case["id"], "olostep_scrape", PolicyContext(),
                        lambda: ol.scrape(target),
                        lambda r: f"Retrieved public page '{r.get('page_title') or target}' ({len(r['markdown'])} chars)",
                        lambda r: {"url": r["url"], "scrape_id": r.get("scrape_id")},
                    )
                    result["olostep"] = {"status": "ok", "url": target, "title": r.get("page_title")}
                    add_evidence(org, case["id"], "public_evidence", r.get("page_title") or target, "olostep",
                                 {"url": target, "excerpt": r["markdown"][:500]}, links, "verified")
                except Denied:
                    raise
                except Exception as e:  # noqa: BLE001
                    result["olostep"] = {"status": "error", "error": redact(str(e))[:200]}

        domain = buyer.get("domain")
        if domain:
            # An explicit invoice domain is independent of the company lookup.
            async with asyncio.TaskGroup() as tasks:
                tasks.create_task(verify_company())
                tasks.create_task(scrape_evidence(f"https://{domain}"))
        else:
            await scrape_evidence(await verify_company())

        # --- Risk heuristics from facts actually gathered
        v = result["crustdata"] or {}
        score, reasons = 50, []
        if v.get("status") == "verified":
            score -= 20
            reasons.append("Company identity verified by Crustdata")
            if (v.get("confidence") or 0) < 0.8:
                score += 10
                reasons.append("Low match confidence")
        elif v.get("status") == "no_match":
            score += 25
            reasons.append("No company record found")
        else:
            reasons.append("Verification unavailable; neutral baseline")
        past = [i for i in store.invoices.list(org, buyer_id=buyer["id"]) if i["status"] == "paid"]
        if past:
            score -= 10
            reasons.append(f"{len(past)} previously paid invoice(s)")
        score = max(0, min(100, score))
        result["risk"] = {"score": score, "band": "low" if score < 35 else "medium" if score < 65 else "high",
                          "reasons": reasons, "method": "transparent heuristic, not a credit score"}
        with store.serialized():
            if store.cases.get(case["id"], org)["status"] == "open":
                store.cases.update(case["id"], org, {"status": "investigated"})
        log_event(org, case["id"], "investigation", "assess_buyer_risk", "ok",
                  f"Buyer risk {result['risk']['band']} ({score}/100): " + "; ".join(reasons), result["risk"])
        store.buyers.update(buyer["id"], org, {"risk": result["risk"]})
        return result


# ================================================================ 4. Planning agent
class PlanningAgent:
    name = "planning"

    @staticmethod
    def draft(inv: dict, buyer: dict, interest: dict, as_of: date | None = None) -> dict:
        disputed = inv["status"] == "disputed"
        out = D(inv["outstanding"])
        today = as_of or date.today()

        def step(offset: int, action: str, tool: str, why: str, status: str = "pending"):
            return {"day": offset, "date": str(today + timedelta(days=offset)), "action": action, "tool": tool,
                    "rationale": why, "status": status}

        if disputed:
            steps = [
                step(0, "Pause automated reminders", "send_reminder", "Invoice is disputed; policy blocks reminders until resolved", "done"),
                step(1, "Review delivery proof and the itemised dispute", "generate_report", "Evidence is needed to evaluate the claim"),
                step(5, "Evaluate settlement or revised payment schedule", "evaluate_settlement", "Offers beyond owner limits need approval"),
                step(14, "Prepare escalation package if unresolved", "generate_report", "Keeps MSME Samadhaan filing ready"),
            ]
            strategy = "dispute_resolution"
        elif inv["days_overdue"] > 45:
            steps = [step(0, "Send firm reminder with statutory interest notice", "send_reminder",
                          f"{inv['days_overdue']} days overdue; interest {inr(interest['interest'])} accrued"),
                     step(7, "Follow-up and propose instalment plan", "evaluate_settlement", "Offer structured repayment to avoid escalation"),
                     step(14, "Prepare MSME Samadhaan escalation package", "generate_report", "Delay beyond 45 days qualifies under MSMED Act s.15")]
            strategy = "firm_recovery"
        else:
            first_day = max(0, (parse_date(inv["due_date"]) - today).days + 1)
            steps = [step(first_day, "Send courteous payment reminder", "send_reminder", "Follow up on the overdue balance"),
                     step(first_day + 7, "Second reminder", "send_reminder", "Only if no response to the first"),
                     step(first_day + 14, "Review and escalate tone", "evaluate_settlement", "Re-plan based on buyer response")]
            strategy = "gentle_follow_up"
        return {"strategy": strategy, "steps": steps, "outstanding": str(q(out)),
                "days_overdue": inv["days_overdue"], "statutory_interest": interest["interest"],
                "buyer_verification": (buyer.get("verification") or {}).get("status", "unverified")}

    @staticmethod
    @store.serialized()
    def build_plan(org: str, case: Dict[str, Any], reason: str = "initial") -> Dict[str, Any]:
        case = store.cases.get(case["id"], org)
        inv = invoice_view(store.invoices.get(case["invoice_id"], org))
        buyer = store.buyers.get(case["buyer_id"], org)
        interest = msmed_interest(inv["outstanding"], inv["issue_date"], inv["due_date"],
                                  bank_rate=D(org_settings(org).get("bank_rate", "6.75")))
        version = case.get("plan_version", 0) + 1
        plan = run_tool(org, case["id"], "build_recovery_plan", PolicyContext(), lambda: PlanningAgent.draft(inv, buyer, interest),
                        lambda p: f"Plan v{version} ({p['strategy']}) for {inr(p['outstanding'])}: {len(p['steps'])} steps. Reason: {reason}",
                        lambda p: {"strategy": p["strategy"], "version": version})
        history = list(case.get("plan_history") or [])
        if case.get("plan"):
            history.append({"version": case["plan_version"], "plan": case["plan"], "replaced_because": reason})
        status = case["status"] if case["status"] in ("closed", "disputed", "awaiting_approval", "settlement_agreed") else "plan_active"
        store.cases.update(case["id"], org, {"plan": plan, "plan_version": version, "plan_history": history,
                                             "status": status, "plan_reason": reason})
        return plan


# ================================================================ 5. Communication agent
_DISPUTE = re.compile(r"\b(dispute|disputed|damaged|defective|faulty|not\s+received|never\s+received|shortage|short\s+supply|short-shipped|wrong|incorrect|poor\s+quality|quality\s+issue|overcharg\w*|not\s+agree|disagree|returned|rejected)\b", re.I)
_PROMISE = re.compile(r"\b(will|shall)\s+(pay|transfer|clear|settle|release)\b", re.I)
_EXT = re.compile(r"\b(extension|more\s+time|postpone|cash\s*flow)\b", re.I)
_DISCOUNT = re.compile(r"(\d{1,2}(?:\.\d+)?)\s*%\s*(?:discount|off|reduction|waiver)", re.I)
_OFFER = re.compile(r"(?:pay|settle|offer|transfer|clear)\w*\s+(?:you\s+)?(?:a\s+)?(?:total\s+of\s+|only\s+|about\s+)?(?:INR|Rs\.?|₹)\s*(\d[\d,]*(?:\.\d+)?)", re.I)


class CommunicationAgent:
    name = "communication"

    @staticmethod
    def compose_reminder(inv: Dict[str, Any], buyer: Dict[str, Any], business: str, interest: Dict[str, Any], tone: str) -> Dict[str, str]:
        v = invoice_view(inv)
        lines = [f"Dear {buyer['name']} accounts team,", ""]
        if tone == "firm":
            lines.append(f"Our records show invoice {v['invoice_number']} (issued {v['issue_date']}, due {v['due_date']}) remains unpaid {v['days_overdue']} days after its due date.")
        else:
            lines.append(f"This is a courteous reminder that invoice {v['invoice_number']} (due {v['due_date']}) has an outstanding balance.")
        lines.append(f"Original amount: {inr(v['amount'])}. Received to date: {inr(v['paid_amount'])}. Outstanding: {inr(v['outstanding'])}.")
        if interest["eligible"] and tone == "firm":
            lines.append(f"Under Section 16 of the MSMED Act, 2006, interest of {inr(interest['interest'])} has accrued to date at {interest['rate_pa']}% p.a. (compounded monthly).")
        lines += ["", "Please confirm the payment date, or reply with any query on this invoice so we can resolve it promptly.", "", "Regards,", business]
        return {"subject": f"Payment reminder: invoice {v['invoice_number']} ({inr(v['outstanding'])} outstanding)", "body": "\n".join(lines)}

    @staticmethod
    @store.serialized()
    def send_reminder(org: str, case: Dict[str, Any], tone: str = "courteous", origin: str = "agent") -> Dict[str, Any]:
        case = store.cases.get(case["id"], org)
        inv = store.invoices.get(case["invoice_id"], org)
        buyer = store.buyers.get(case["buyer_id"], org)
        s = org_settings(org)
        if case["status"] in {"closed", "awaiting_approval", "settlement_agreed"} and inv["status"] != "disputed":
            raise Invalid("reminders are paused while the case is closed or on settlement/approval hold")
        if tone not in ("courteous", "firm"):
            raise Invalid("tone must be 'courteous' or 'firm'")
        if balance(inv) <= 0:
            raise Invalid("nothing outstanding on this invoice")
        interest = msmed_interest(balance(inv), inv["issue_date"], inv["due_date"], bank_rate=D(s.get("bank_rate", "6.75")))

        from app.integrations import email
        live = bool(s.get("live_email_enabled")) and not case.get("demo_mode")
        if live and any(m.get("delivery_status") in {"queued", "sending", "unknown"} for m in
                        store.messages.list(org, case_id=case["id"], direction="outbound", kind="reminder")):
            raise Invalid("previous email delivery is pending or uncertain; verify it before sending another reminder")

        def go():
            if live and (not email.configured() or not buyer.get("email_confirmed") or not email.valid_recipient(buyer.get("email"))):
                raise Invalid("Live delivery requires a configured sender and an explicit, valid buyer email")
            msg = CommunicationAgent.compose_reminder(inv, buyer, s.get("business_name", "DuesZero"), interest, tone)
            return store.messages.insert(org, {
                "case_id": case["id"], "invoice_id": inv["id"], "direction": "outbound", "kind": "reminder",
                "channel": "resend" if live else "simulated_email", "to": buyer.get("email") or f"accounts@{buyer.get('domain') or 'buyer.example'}",
                "subject": msg["subject"], "body": msg["body"], "tone": tone,
                "delivery_status": "queued" if live else "simulated",
                "delivery": "Queued for delivery" if live else "simulated (no real email sent)"})
        rec = run_tool(org, case["id"], "send_reminder", policy_ctx(org, inv, origin=origin), go,
                       lambda r: f"Authorised {tone} reminder {'queued for delivery' if live else 'recorded via simulated channel'} to {r['to']}",
                       lambda r: {"message_id": r["id"]})
        inv_ev = _invoice_evidence(org, case["id"])
        add_evidence(org, case["id"], "communication", f"Reminder {'queued' if live else 'simulated'} ({tone})", "communication_agent",
                     {"message_id": rec["id"], "subject": rec["subject"]},
                     [{"to": inv_ev["id"], "relation": "chases"}] if inv_ev else [])
        if not live:
            CommunicationAgent.mark_reminder_step(org, case["id"])
        return rec

    @staticmethod
    def mark_reminder_step(org, case_id):
        current_plan = (store.cases.get(case_id, org) or {}).get("plan")
        if current_plan:
            for step in current_plan["steps"]:
                if step["tool"] == "send_reminder" and step["status"] == "pending" and step["date"] <= str(date.today()):
                    step["status"] = "done"
                    store.cases.update(case_id, org, {"plan": current_plan})
                    break

    @staticmethod
    def classify(text: str) -> Dict[str, Any]:
        findings = scan_for_injection(text)
        labels = []
        if _DISPUTE.search(text):
            labels.append("dispute")
        if _PROMISE.search(text):
            labels.append("promise_to_pay")
        if _EXT.search(text):
            labels.append("extension_request")
        disc = _DISCOUNT.search(text)
        offer = _OFFER.search(text)
        terms = sorted({m.group(0).lower() for m in _DISPUTE.finditer(text)})
        if disc or offer:
            labels.append("settlement_offer")
        return {"labels": labels or ["acknowledgement"], "dispute_terms": terms,
                "requested_discount_pct": float(disc.group(1)) if disc else None,
                "offered_amount": str(q(D(offer.group(1)))) if offer else None,
                "injection_findings": findings}

    @staticmethod
    async def receive_buyer_message_async(org: str, case: Dict[str, Any], text: str) -> Dict[str, Any]:
        from app.workflows import structured, supervisor
        if not text.strip() or len(text) > 5000:
            raise Invalid("message text must be between 1 and 5000 characters")
        mode = supervisor.mode()
        model = None
        if mode == "llm_supervised" and not scan_for_injection(text):
            try:
                model = await structured.reply(text)
            except structured.FAILURES:
                mode = "deterministic_fallback"
        elif mode == "llm_supervised":
            mode = "deterministic"
        return await asyncio.to_thread(CommunicationAgent.receive_buyer_message, org, case, text,
                                       model=model, classification_mode=mode)

    @staticmethod
    def receive_buyer_message(org: str, case: Dict[str, Any], text: str, *, model=None, classification_mode="deterministic") -> Dict[str, Any]:
        text = (text or "").strip()
        if not text:
            raise Invalid("message text is required")
        if len(text) > 5000:
            raise Invalid("message exceeds 5000 characters")
        inv = store.invoices.get(case["invoice_id"], org)
        def classify():
            cls = CommunicationAgent.classify(text)
            cls["classification_mode"] = classification_mode
            if model is not None and not cls["injection_findings"]:
                # A model may add holds or semantic context, never remove regex-detected disputes
                # or invent monetary terms that cause a settlement to be accepted.
                labels = set(cls["labels"]) | set(model["labels"])
                if len(labels) > 1:
                    labels.discard("acknowledgement")
                cls["labels"] = sorted(labels)
                cls["dispute_terms"] = sorted(set(cls["dispute_terms"]) | set(model["dispute_terms"]))
                cls["offer_evidence"] = model["offer_evidence"]
                cls["settlement_requires_review"] = "settlement_offer" in labels and (
                    "settlement_offer" not in model["labels"] or not (cls["offered_amount"] or cls["requested_discount_pct"]))
            return cls
        cls = run_tool(org, case["id"], "classify_buyer_message", PolicyContext(),
                       classify,
                       lambda c: f"Buyer message classified: {', '.join(c['labels'])}"
                                 + (f"; {len(c['injection_findings'])} embedded instruction(s) ignored" if c["injection_findings"] else ""),
                       lambda c: c)
        rec = store.messages.insert(org, {"case_id": case["id"], "invoice_id": inv["id"], "direction": "inbound", "kind": "buyer_reply",
                                          "channel": "simulated_email", "body": text, "classification": cls})
        inv_ev = _invoice_evidence(org, case["id"])
        add_evidence(org, case["id"], "communication", "Buyer reply: " + ", ".join(cls["labels"]), "buyer_message",
                     {"message_id": rec["id"], "excerpt": text[:240]},
                     [{"to": inv_ev["id"], "relation": "responds_to"}] if inv_ev else [])
        return {"message": rec, "classification": cls}


# ================================================================ 6. Negotiation agent
class NegotiationAgent:
    name = "negotiation"

    @staticmethod
    @store.serialized()
    def open_dispute(org: str, case: Dict[str, Any], classification: Dict[str, Any]) -> Dict[str, Any]:
        inv = store.invoices.get(case["invoice_id"], org)
        if inv["status"] in ("paid", "cancelled"):
            raise Invalid("cannot dispute a settled invoice")
        store.invoices.update(inv["id"], org, {"status": "disputed"})
        store.cases.update(case["id"], org, {"status": "disputed",
                                             "dispute": {"terms": classification["dispute_terms"], "opened_at": store.now()}})
        log_event(org, case["id"], "negotiation", "open_dispute", "ok",
                  "Invoice flagged disputed (" + ", ".join(classification["dispute_terms"] or ["buyer claim"]) + "); reminders paused", {})
        return store.cases.get(case["id"], org)

    @staticmethod
    @store.serialized()
    def evaluate(org: str, case: Dict[str, Any], offered_amount: Any = None, discount_pct: Any = None,
                 rationale: str = "", installments: Optional[list[dict[str, str]]] = None) -> Dict[str, Any]:
        case = store.cases.get(case["id"], org)
        inv = store.invoices.get(case["invoice_id"], org)
        if case["status"] == "settlement_agreed" or inv.get("settlement_target_paid") is not None:
            raise Invalid("an accepted settlement is already in effect")
        out = balance(inv)
        if out <= 0:
            raise Invalid("nothing outstanding")
        schedule = []
        if installments:
            if not 2 <= len(installments) <= 12:
                raise Invalid("payment plans require two to twelve installments")
            if discount_pct is not None or offered_amount is not None:
                raise Invalid("the installment amounts define the settlement offer")
            previous = date.today() - timedelta(days=1)
            for item in installments:
                try:
                    due = parse_date(item["due_date"])
                    amount = q(D(item["amount"]))
                except (KeyError, ValueError, ArithmeticError):
                    raise Invalid("each installment requires a valid date and amount")
                if due <= previous or amount <= 0:
                    raise Invalid("installment dates must increase from today and amounts must be positive")
                schedule.append({"due_date": str(due), "amount": str(amount)})
                previous = due
            offered_amount = sum((D(row["amount"]) for row in schedule), Decimal(0))
        try:
            if offered_amount is not None:
                offer = q(D(offered_amount))
                pct = float((out - offer) / out * 100)
            elif discount_pct is not None:
                pct = float(discount_pct)
                offer = q(out * (Decimal(100) - Decimal(str(pct))) / Decimal(100))
            else:
                raise Invalid("provide offered_amount or discount_pct")
        except Invalid:
            raise
        except Exception:  # noqa: BLE001
            raise Invalid("offered_amount/discount_pct is not a valid number")
        if offer <= 0 or offer > out or pct < 0 or pct >= 100:
            raise Invalid("offer must be above zero and not exceed the outstanding balance")
        s = org_settings(org)
        limit = float(s.get("max_auto_discount_pct", 5.0))
        d = authorize("accept_settlement", policy_ctx(org, inv, discount_pct=pct, has_installments=bool(schedule)))
        result: Dict[str, Any] = {"outstanding": str(out), "offer": str(offer), "discount_pct": pct,
                                  "shortfall": str(q(out - offer)), "limit_pct": limit,
                                  "within_policy": d.allowed, "rule": d.rule}
        log_event(org, case["id"], "negotiation", "evaluate_settlement", "ok",
                  f"Offer {inr(offer)} on {inr(out)} = {pct:.1f}% discount. {d.reason}",
                  result, "moderate", d.rule)
        if d.allowed:
            result["decision"] = "accepted"
            result["outcome"] = NegotiationAgent._accept(org, case, offer, pct, auto=True)
        elif d.requires_approval:
            ap = store.approvals.insert(org, {
                "case_id": case["id"], "invoice_id": inv["id"], "kind": "settlement", "status": "pending", "risk": "high",
                "expires_at": (datetime.now(timezone.utc) + timedelta(days=settings.APPROVAL_TTL_DAYS)).isoformat(),
                "title": f"Settlement at {pct:.1f}% discount on {inv['invoice_number']}",
                "summary": f"Buyer offers {inr(offer)} against {inr(out)} outstanding (shortfall {inr(out - offer)}). {d.reason}.",
                "proposal": {"offer": str(offer), "discount_pct": pct, "outstanding": str(out), "rationale": rationale,
                             **({"installments": schedule} if schedule else {})},
                "recommended": "counter" if pct > 15 else "approve"})
            log_event(org, case["id"], "negotiation", "create_approval_request", "needs_approval",
                      f"Escalated to owner: {ap['title']}", {"approval_id": ap["id"]}, "high", d.rule)
            store.cases.update(case["id"], org, {"status": "awaiting_approval"})
            result["decision"] = "approval_required"
            result["approval_id"] = ap["id"]
            if schedule:
                result["installments"] = schedule
        else:
            result["decision"] = "rejected"
        return result

    @staticmethod
    @store.atomic()
    def _accept(org: str, case: Dict[str, Any], offer: Decimal, pct: float, auto: bool,
                approved_by: Optional[str] = None, installments: Optional[list[dict[str, str]]] = None) -> Dict[str, Any]:
        inv = store.invoices.get(case["invoice_id"], org)
        paid_before = D(inv["paid_amount"])
        settlement = {"amount": str(offer), "discount_pct": pct, "auto_approved": auto,
                      "paid_at_acceptance": str(paid_before),
                      "agreed_waiver": str(q(balance(inv) - offer)),
                      "approved_by": approved_by, "accepted_at": store.now(),
                      **({"installments": installments} if installments else {})}
        store.cases.update(case["id"], org, {"settlement": settlement, "status": "settlement_agreed"})
        invoice_patch = {"settlement_target_paid": str(q(paid_before + offer))}
        if inv["status"] == "disputed":
            invoice_patch["status"] = "partially_paid" if paid_before > 0 else "open"
        store.invoices.update(inv["id"], org, invoice_patch)
        inv_ev = _invoice_evidence(org, case["id"])
        add_evidence(org, case["id"], "settlement", f"Settlement {inr(offer)}", "negotiation_agent", settlement,
                     [{"to": inv_ev["id"], "relation": "settles"}] if inv_ev else [])
        log_event(org, case["id"], "negotiation", "accept_settlement", "ok",
                  f"Settlement of {inr(offer)} ({pct:.1f}% discount) accepted"
                  + (" within policy" if auto else f" with owner approval ({approved_by})"), settlement, "high")
        return settlement

    @staticmethod
    @store.atomic()
    def reconcile_legacy_settlement(org: str, case_id: str, owner: str) -> dict:
        case = store.cases.get(case_id, org)
        inv = store.invoices.get(case["invoice_id"], org)
        settlement = case.get("settlement")
        if not settlement or case["status"] != "settlement_agreed":
            raise Invalid("no active legacy settlement to reconcile")
        if inv.get("settlement_target_paid") is not None:
            return invoice_view(inv)
        offer = D(settlement["amount"])
        candidates = set()
        if settlement.get("auto_approved"):
            for event in store.events.list(org, case_id=case_id, tool="evaluate_settlement", status="ok"):
                detail = event.get("detail") or {}
                if (event["created_at"] <= settlement["accepted_at"] and detail.get("within_policy")
                        and detail.get("offer") and D(detail["offer"]) == offer):
                    candidates.add(D(detail["outstanding"]))
        else:
            for approval in store.approvals.list(org, case_id=case_id, status="approved"):
                proposal = approval.get("proposal") or {}
                if (approval.get("decided_by") == settlement.get("approved_by")
                        and proposal.get("offer") and D(proposal["offer"]) == offer):
                    candidates.add(D(proposal["outstanding"]))
        if len(candidates) != 1:
            raise Invalid("historical acceptance balance is ambiguous; manual evidence review required")
        before = candidates.pop()
        target = q(D(inv["amount"]) - before + offer)
        paid = D(inv["paid_amount"])
        confirmed = sum((D(p["amount"]) for p in store.payments.list(org, invoice_id=inv["id"], status="confirmed")), Decimal(0))
        if not (Decimal(0) < offer <= before <= D(inv["amount"])) or paid != confirmed or paid > target or paid < target - offer:
            raise Invalid("historical payment totals do not match agreed terms; manual evidence review required")
        agreed = q(before - offer)
        patch = {"settlement_target_paid": str(target)}
        repaired = {**settlement, "paid_at_acceptance": str(q(target - offer)), "agreed_waiver": str(agreed)}
        case_patch = {"settlement": repaired}
        if paid == target:
            patch.update({"waived_amount": str(agreed), "status": "paid"})
            repaired.update({"fulfilled_at": store.now(), "waived_amount": str(agreed)})
            case_patch["status"] = "closed"
            add_evidence(org, case_id, "settlement_waiver", f"Agreed waiver {inr(agreed)}", "owner_reconciliation",
                         {"waived_amount": str(agreed), "reconciled_by": owner})
        store.cases.update(case_id, org, case_patch)
        updated = store.invoices.update(inv["id"], org, patch)
        log_event(org, case_id, "reconciliation", "repair_legacy_settlement", "ok",
                  "Owner reconciled historical settlement against approval and confirmed payments.",
                  {"target_paid": str(target), "waived_amount": updated.get("waived_amount", "0.00")})
        return invoice_view(updated)

    @staticmethod
    @store.atomic()
    def resolve_approval(org: str, approval_id: str, decision: str, user: str, note: str = "") -> Dict[str, Any]:
        ap = store.approvals.get(approval_id, org)
        if not ap:
            raise Invalid("approval not found")
        if ap["status"] != "pending":
            raise Invalid(f"approval already {ap['status']}")
        if decision not in ("approve", "reject"):
            raise Invalid("decision must be 'approve' or 'reject'")
        case = store.cases.get(ap["case_id"], org)
        p = ap["proposal"]
        if decision == "approve":
            expires = datetime.fromisoformat(ap["expires_at"]) if ap.get("expires_at") else (
                datetime.fromisoformat(ap["created_at"]) + timedelta(days=settings.APPROVAL_TTL_DAYS)
            )
            if expires <= datetime.now(timezone.utc):
                raise Invalid("approval expired; evaluate a new settlement")
            invoice = store.invoices.get(ap["invoice_id"], org)
            if case["status"] != "awaiting_approval" or balance(invoice) != D(p["outstanding"]):
                raise Invalid("the case or invoice balance changed; evaluate a new settlement")
            installments = p.get("installments")
            if installments and parse_date(installments[0]["due_date"]) < date.today():
                raise Invalid("the installment schedule has expired; evaluate a new settlement")
            NegotiationAgent._accept(org, case, D(p["offer"]), float(p["discount_pct"]), auto=False,
                                     approved_by=user, installments=installments)
        else:
            inv = store.invoices.get(case["invoice_id"], org)
            if case["status"] == "awaiting_approval":
                other_pending = any(row["id"] != approval_id for row in
                                    store.approvals.list(org, case_id=case["id"], status="pending"))
                if not other_pending:
                    status = "disputed" if inv["status"] == "disputed" else "plan_active"
                    store.cases.update(case["id"], org, {"status": status})
            log_event(org, case["id"], "negotiation", "settlement_rejected", "ok",
                      f"Owner rejected settlement: {note or 'no reason given'}", {}, "high")
        return store.approvals.update(approval_id, org, {"status": "approved" if decision == "approve" else "rejected",
                                                         "decided_by": user, "decided_at": store.now(), "note": note})


# ---------------------------------------------------------------- guard demonstrations
def attempt_tool_from_document(org: str, case_id: Optional[str], tool: str, extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """A document tries to make the system act. Mutating tools are always denied by policy."""
    try:
        run_tool(org, case_id, tool, PolicyContext(origin="document", extra=extra or {}), lambda: None, lambda _: "executed")
        return {"executed": True}
    except Denied as d:
        return {"executed": False, "reason": d.decision.reason, "rule": d.decision.rule}


async def notify_n8n(org: str, case_id: Optional[str], event: str, payload: Dict[str, Any],
                     automation_id: Optional[str] = None) -> Dict[str, Any]:
    """Fire enabled n8n automations for an event. Reports honest status if n8n is not configured."""
    autos = store.automations.list(org, event=event)
    if automation_id:
        autos = [a for a in autos if a["id"] == automation_id]
    else:
        autos = [a for a in autos if a.get("enabled")]
    results = []
    for a in autos:
        if not n8n.configured():
            res = {"status": "not_configured", "detail": "n8n URL or signing secret missing; event recorded locally only"}
        else:
            try:
                r = await n8n.trigger(event, payload)
                res = {"status": "delivered" if r["ok"] else "failed", **r}
            except Exception as e:  # noqa: BLE001
                res = {"status": "failed", "error": redact(str(e))[:160]}
        store.automations.update(a["id"], org, {"last_run": store.now(), "last_status": res["status"], "runs": a.get("runs", 0) + 1})
        log_event(org, case_id, "automation", "n8n_trigger", "ok" if res["status"] == "delivered" else "blocked",
                  f"Automation '{a['name']}' on {event}: {res['status']}", res)
        results.append(res)
    return {"triggered": len(autos), "results": results}
