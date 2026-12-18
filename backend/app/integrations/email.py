"""Explicit opt-in Resend delivery, with conservative crash handling."""
import asyncio
import re

import httpx

from app import store
from app.core.config import settings


def configured() -> bool:
    return bool((settings.RESEND_API_KEY or "").strip() and settings.RESEND_FROM_EMAIL.strip())


def valid_recipient(value: str | None) -> bool:
    if not value or not re.fullmatch(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+", value):
        return False
    domain = value.rsplit("@", 1)[-1].lower()
    return domain not in {"example.com", "example.org", "example.net"} and not domain.endswith((".example", ".test", ".invalid", ".localhost"))


def _claim(org, message_id):
    from app.engine.recovery import balance, org_settings, policy_ctx
    from app.engine.security import authorize

    with store.atomic():
        msg = store.messages.get(message_id, org)
        if msg["channel"] != "resend":
            return msg, False
        if msg.get("delivery_status") == "sending":
            # The provider may already have accepted this request before a crash.
            return store.messages.update(message_id, org, {
                "delivery_status": "unknown", "delivery": "Delivery uncertain; check provider before retrying"}), False
        if msg.get("delivery_status") != "queued":
            return msg, False
        case = store.cases.get(msg["case_id"], org)
        inv = store.invoices.get(msg["invoice_id"], org)
        buyer = store.buyers.get(case["buyer_id"], org)
        workspace = org_settings(org)
        ctx = policy_ctx(org, inv)
        # The queued record itself counts toward the frequency cap.
        ctx.reminders_in_last_14d = max(0, ctx.reminders_in_last_14d - 1)
        allowed = authorize("send_reminder", ctx).allowed
        if (not configured() or not workspace.get("live_email_enabled") or not allowed
                or case.get("demo_mode") or case["status"] in {"closed", "disputed", "awaiting_approval", "settlement_agreed"}
                or balance(inv) <= 0 or not buyer.get("email_confirmed") or not valid_recipient(buyer.get("email")) or msg["to"] != buyer["email"]):
            return store.messages.update(message_id, org, {
                "delivery_status": "blocked", "delivery": "Not sent: delivery configuration or case policy changed"}), False
        return store.messages.update(message_id, org, {
            "delivery_status": "sending", "delivery": "Dispatch in progress; check provider if interrupted"}), True


def _save(org, msg, status, description, provider_id=None):
    from app.engine.recovery import log_event

    with store.atomic():
        patch = {"delivery_status": status, "delivery": description}
        if provider_id:
            patch["provider_message_id"] = provider_id
        updated = store.messages.update(msg["id"], org, patch)
        log_event(org, msg["case_id"], "communication", "deliver_reminder",
                  "ok" if status == "accepted" else "error", description,
                  {"message_id": msg["id"], "provider_id": provider_id})
        if status == "accepted":
            from app.engine.recovery import CommunicationAgent
            CommunicationAgent.mark_reminder_step(org, msg["case_id"])
        return updated


async def deliver(org: str, msg: dict) -> dict:
    if msg["channel"] != "resend":
        return msg
    msg, send = await asyncio.to_thread(_claim, org, msg["id"])
    if not send:
        return msg
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                "https://api.resend.com/emails",
                headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}", "Idempotency-Key": f"dueszero/{msg['id']}"},
                json={"from": settings.RESEND_FROM_EMAIL, "to": [msg["to"]],
                      "subject": msg["subject"], "text": msg["body"]})
        response.raise_for_status()
        provider_id = response.json()["id"]
        if not isinstance(provider_id, str) or not provider_id:
            raise ValueError("missing provider acceptance ID")
    except httpx.HTTPStatusError as e:
        if 400 <= e.response.status_code < 500:
            return await asyncio.to_thread(_save, org, msg, "failed", f"Provider rejected email (HTTP {e.response.status_code})")
        return await asyncio.to_thread(_save, org, msg, "unknown", "Provider outcome unknown; check provider before retrying")
    except (httpx.HTTPError, TimeoutError, ValueError, TypeError, KeyError):
        return await asyncio.to_thread(_save, org, msg, "unknown", "Provider outcome unknown; check provider before retrying")
    return await asyncio.to_thread(_save, org, msg, "accepted", "Accepted by email provider; inbox delivery not verified", provider_id)
