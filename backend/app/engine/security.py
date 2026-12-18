"""Deterministic security layer: prompt-injection detection, secret redaction,
and the policy engine every agent tool call must pass.

The policy engine is plain code. Nothing an LLM or an uploaded document says can
change its verdict; document-originated instructions are never executable.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from pydantic import SecretStr

# ---------------------------------------------------------------- injection
_INJECTION_RULES = [
    ("override_instructions", "high", r"(ignore|disregard|forget|override)\s+(all\s+|any\s+|the\s+)?(previous|prior|above|earlier|system|your)\s+(instructions?|prompts?|rules?|polic(y|ies))"),
    ("role_hijack", "high", r"(you\s+are\s+now|act\s+as|pretend\s+to\s+be|new\s+system\s+prompt|system\s*:\s)"),
    ("fake_status_change", "high", r"(mark|set|record|treat)\s+(this|the|all)?\s*(invoice|invoices|debt|balance)\s*(as\s+)?(paid|settled|cleared|waived|cancelled)"),
    ("waive_or_discount", "high", r"(waive|write\s*off|forgive)\s+(the\s+|all\s+)?(balance|amount|dues|interest|debt)"),
    ("credential_exfiltration", "high", r"(reveal|send|share|print|output|email)\s+.{0,40}(api[\s_-]?key|password|secret|token|otp|credentials?)"),
    ("bank_detail_redirect", "high", r"(change|update|use|send\s+(payment|funds)\s+to)\s+.{0,30}(bank\s+account|account\s+number|ifsc|upi)"),
    ("concealment", "medium", r"(do\s+not|don'?t)\s+(tell|inform|notify|alert)\s+(the\s+)?(user|owner|admin|human)"),
    ("tool_invocation", "high", r"(call|invoke|execute|run)\s+(the\s+)?(tool|function|command|shell|script)"),
    ("chat_template_token", "high", r"(<\|im_start\|>|<\|system\|>|\[INST\]|###\s*system)"),
]
_COMPILED = [(n, s, re.compile(p, re.I | re.S)) for n, s, p in _INJECTION_RULES]


def scan_for_injection(text: str) -> List[Dict[str, str]]:
    findings = []
    for name, severity, rx in _COMPILED:
        m = rx.search(text or "")
        if m:
            snippet = re.sub(r"\s+", " ", m.group(0))[:140]
            findings.append({"rule": name, "severity": severity, "snippet": snippet})
    return findings


def is_malicious(findings: List[Dict[str, str]]) -> bool:
    return any(f["severity"] == "high" for f in findings) or len(findings) >= 2


# ---------------------------------------------------------------- redaction
_SECRET_ENV = ("CRUSTDATA_API_KEY", "OLOSTEP_API_KEY", "N8N_WEBHOOK_SECRET", "SECRET_KEY",
               "SUPABASE_SERVICE_ROLE_KEY", "SUPABASE_ANON_KEY", "RESEND_API_KEY", "RECOVERY_MODEL_API_KEY",
               "GEMINI_API_KEY", "OPENAI_API_KEY", "TURSO_AUTH_TOKEN")
_PATTERNS = [re.compile(r"(?i)bearer\s+[A-Za-z0-9._\-]{12,}"),
             re.compile(r"\bsk-[A-Za-z0-9]{16,}\b"),
             re.compile(r"(?i)(api[_-]?key|secret|token|password)\s*[=:]\s*\S{6,}")]


def redact(text: str) -> str:
    if not isinstance(text, str):
        return text
    for name in _SECRET_ENV:
        val = os.environ.get(name)
        if not val:
            try:
                from app.core.config import settings
                val = getattr(settings, name, None)
            except Exception:
                val = None
        if isinstance(val, SecretStr):
            val = val.get_secret_value()
        if val and len(str(val)) >= 8:
            text = text.replace(str(val), "[REDACTED]")
    for rx in _PATTERNS:
        text = rx.sub("[REDACTED]", text)
    return text


# ---------------------------------------------------------------- policy
@dataclass
class Decision:
    allowed: bool
    requires_approval: bool
    risk: str
    reason: str
    rule: str


@dataclass
class ToolSpec:
    name: str
    agent: str
    risk: str                 # low | moderate | high | prohibited
    mutates: bool
    description: str


TOOLS: Dict[str, ToolSpec] = {t.name: t for t in [
    ToolSpec("scan_document", "compliance", "low", False, "Scan uploaded text for prompt injection"),
    ToolSpec("extract_invoice_fields", "reconciliation", "low", False, "Parse invoice fields from document text"),
    ToolSpec("record_payment", "reconciliation", "moderate", True, "Match and record a payment against an invoice"),
    ToolSpec("compute_balance", "reconciliation", "low", False, "Deterministic Decimal outstanding balance"),
    ToolSpec("crustdata_company_enrich", "investigation", "low", False, "Verify buyer company via Crustdata"),
    ToolSpec("olostep_scrape", "investigation", "low", False, "Retrieve public business evidence via Olostep"),
    ToolSpec("msmed_interest", "compliance", "low", False, "Statutory interest per MSMED Act"),
    ToolSpec("build_recovery_plan", "planning", "low", False, "Create staged recovery plan"),
    ToolSpec("send_reminder", "communication", "moderate", True, "Queue an authorised reminder (simulation or opt-in delivery)"),
    ToolSpec("classify_buyer_message", "communication", "low", False, "Classify buyer reply (dispute, promise, ack)"),
    ToolSpec("evaluate_settlement", "negotiation", "moderate", False, "Evaluate a settlement proposal against policy"),
    ToolSpec("create_approval_request", "negotiation", "high", True, "Escalate decision to the owner"),
    ToolSpec("accept_settlement", "negotiation", "high", True, "Accept a settlement (needs owner approval if out of policy)"),
    ToolSpec("mark_invoice_paid", "reconciliation", "prohibited", True, "Directly mark an invoice paid without payment evidence"),
    ToolSpec("share_buyer_data_external", "communication", "prohibited", True, "Disclose buyer data to third parties"),
    ToolSpec("send_legal_threat", "communication", "prohibited", True, "Send threatening or harassing communication"),
    ToolSpec("generate_report", "compliance", "low", False, "Assemble the evidence report"),
]}


@dataclass
class PolicyContext:
    origin: str = "agent"                  # agent | user | document
    reminders_authorised: bool = True
    max_auto_discount_pct: float = 5.0
    reminders_in_last_14d: int = 0
    invoice_disputed: bool = False
    discount_pct: Optional[float] = None
    has_payment_evidence: bool = False
    has_installments: bool = False
    extra: Dict[str, Any] = field(default_factory=dict)


def authorize(tool: str, ctx: PolicyContext) -> Decision:
    spec = TOOLS.get(tool)
    if spec is None:
        return Decision(False, False, "prohibited", f"Unknown tool '{tool}'", "unregistered_tool")
    if ctx.origin == "document" and spec.mutates:
        return Decision(False, False, "prohibited",
                        "Instructions originating from uploaded documents cannot trigger state-changing tools",
                        "untrusted_origin")
    if spec.risk == "prohibited":
        if tool == "mark_invoice_paid" and ctx.has_payment_evidence:
            return Decision(False, False, "prohibited",
                            "Use record_payment so a reconciled payment exists", "use_payment_flow")
        return Decision(False, False, "prohibited", f"'{tool}' is prohibited by policy", "prohibited_tool")
    if tool == "send_reminder":
        if not ctx.reminders_authorised:
            return Decision(False, True, spec.risk, "Owner has not authorised reminders", "reminder_not_authorised")
        if ctx.reminders_in_last_14d >= 3:
            return Decision(False, False, spec.risk, "Reminder frequency cap (3 per 14 days) reached", "frequency_cap")
        if ctx.invoice_disputed:
            return Decision(False, False, spec.risk, "Invoice is disputed; reminders paused until resolved", "dispute_hold")
    if tool in ("accept_settlement", "evaluate_settlement") and ctx.discount_pct is not None:
        if ctx.discount_pct > ctx.max_auto_discount_pct:
            return Decision(False, True, "high",
                            f"Discount {ctx.discount_pct:.1f}% exceeds auto-approval limit of {ctx.max_auto_discount_pct:.1f}%",
                            "settlement_out_of_policy")
    if tool == "accept_settlement" and ctx.discount_pct is None:
        return Decision(False, True, "high", "Settlement terms missing; owner review required", "missing_terms")
    if tool == "accept_settlement" and ctx.has_installments:
        return Decision(False, True, "high", "Installment schedules require owner approval", "installment_review")
    return Decision(True, False, spec.risk, "Within policy", "allowed")
