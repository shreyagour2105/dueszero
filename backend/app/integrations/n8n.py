"""Deliver signed recovery events and require a matching n8n acknowledgment."""
import hashlib
import hmac
import json
import re
import time
import uuid
from typing import Any

import httpx

from app import store
from app.core.config import settings

EVENTS = ("reminder.sent", "case.disputed", "approval.requested", "approval.decided")
SIGNATURE_HEADER = "x-dueszero-signature"
REPLAY_WINDOW_SECONDS = 300


def accept(event: str, signed: str, signature: str) -> tuple[int, dict]:
    rejected = {"accepted": False}
    secret = settings.N8N_WEBHOOK_SECRET
    if not secret or event not in EVENTS or not re.fullmatch(r"[0-9a-f]{64}", signature):
        return 401, rejected
    try:
        message = signed.encode()
        expected = hmac.digest(secret.encode(), message, "sha256").hex()
        if not hmac.compare_digest(expected, signature):
            return 401, rejected
        packet = json.loads(signed)
        event_id = packet["event_id"]
        sent_at = packet["sent_at"]
        current = int(time.time())
        if (packet["event"] != event or str(uuid.UUID(event_id)) != event_id
                or type(sent_at) is not int or abs(current - sent_at) > REPLAY_WINDOW_SECONDS
                or not isinstance(packet["payload"], dict)):
            return 401, rejected
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return 401, rejected
    if not store.accept_n8n_receipt(
        event_id, event, hashlib.sha256(message).hexdigest(), sent_at + REPLAY_WINDOW_SECONDS, current,
    ):
        return 409, rejected
    return 200, {"accepted": True, "event_id": event_id}


def configured() -> bool:
    return bool(settings.N8N_BASE_URL and settings.N8N_WEBHOOK_SECRET)


async def trigger(event: str, payload: dict[str, Any]) -> dict[str, Any]:
    if event not in EVENTS or not configured():
        raise ValueError("unsupported event or n8n signing configuration is incomplete")
    event_id = str(uuid.uuid4())
    signed = json.dumps({
        "event": event, "event_id": event_id, "sent_at": int(time.time()), "payload": payload,
    }, separators=(",", ":"), default=str)
    signature = hmac.new(settings.N8N_WEBHOOK_SECRET.encode(), signed.encode(), hashlib.sha256).hexdigest()
    async with httpx.AsyncClient(timeout=15) as client:
        for attempt in range(2):
            try:
                response = await client.post(
                    f"{settings.N8N_BASE_URL.rstrip('/')}/webhook/dueszero-{event}",
                    json={"signed": signed}, headers={SIGNATURE_HEADER: signature},
                )
            except httpx.TransportError:
                if attempt:
                    raise
            else:
                if response.status_code < 500 or attempt:
                    break
    try:
        acknowledgment = response.json()
    except ValueError:
        acknowledgment = None
    ok = (response.is_success and isinstance(acknowledgment, dict)
          and acknowledgment.get("accepted") is True and acknowledgment.get("event_id") == event_id
          and len(acknowledgment) == 2)
    return {"http_status": response.status_code, "ok": ok, "event_id": event_id}
