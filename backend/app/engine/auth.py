"""Minimal stdlib auth: PBKDF2 password hashing + HMAC-signed bearer tokens."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import time
from typing import Any, Dict, Optional

from fastapi import Depends, Header, HTTPException

from app import store
from app.core.config import settings

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def hash_password(pw: str, salt: Optional[bytes] = None) -> str:
    salt = salt or os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, 200_000)
    return base64.b64encode(salt).decode() + "$" + base64.b64encode(dk).decode()


def verify_password(pw: str, stored: str) -> bool:
    try:
        s, _ = stored.split("$")
        return hmac.compare_digest(hash_password(pw, base64.b64decode(s)), stored)
    except Exception:  # noqa: BLE001
        return False


def _sign(payload: bytes) -> str:
    return hmac.new(settings.SECRET_KEY.encode(), payload, hashlib.sha256).hexdigest()


def make_token(user: Dict[str, Any]) -> str:
    body = base64.urlsafe_b64encode(json.dumps({"sub": user["id"], "org": user["org_id"], "exp": int(time.time()) + settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60}).encode())
    return body.decode() + "." + _sign(body)


def read_token(token: str) -> Optional[Dict[str, Any]]:
    try:
        body, sig = token.split(".")
        if not hmac.compare_digest(sig, _sign(body.encode())):
            return None
        data = json.loads(base64.urlsafe_b64decode(body))
        return data if data["exp"] > time.time() else None
    except Exception:  # noqa: BLE001
        return None


def validate_credentials(email: str, password: str) -> None:
    if not _EMAIL.match(email or ""):
        raise ValueError("enter a valid email address")
    if len(password or "") < 8:
        raise ValueError("password must be at least 8 characters")


@store.atomic()
def register(email: str, password: str, name: str, business: str) -> Dict[str, Any]:
    email = email.lower().strip()
    validate_credentials(email, password)
    if any(u["email"] == email for u in store.users.list(None)):
        raise ValueError("an account with this email already exists")
    org = store.new_id()
    user = store.users.insert(org, {"email": email, "name": name.strip() or email.split("@")[0],
                                    "password_hash": hash_password(password), "role": "owner"})
    store.settings_t.insert(org, {"reminders_authorised": True, "max_auto_discount_pct": settings.POLICY_MAX_AUTO_DISCOUNT_PCT,
                                  "bank_rate": "6.75", "business_name": business.strip() or "My business", "timezone": "Asia/Kolkata"})
    return user


def login(email: str, password: str) -> Optional[Dict[str, Any]]:
    email = (email or "").lower().strip()
    for u in store.users.list(None):
        if u["email"] == email and verify_password(password or "", u["password_hash"]):
            return u
    return None


def public_user(u: Dict[str, Any]) -> Dict[str, Any]:
    return {"id": u["id"], "email": u["email"], "name": u["name"], "role": u["role"], "org_id": u["org_id"]}


def current_claims(authorization: Optional[str] = Header(default=None)) -> Dict[str, Any]:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="authentication required")
    data = read_token(authorization.split(" ", 1)[1])
    if not data:
        raise HTTPException(status_code=401, detail="invalid or expired token")
    return data


def current_user(data=Depends(current_claims)) -> Dict[str, Any]:
    with store.committed_reads():
        user = store.users.get(data["sub"], data["org"])
    if not user:
        raise HTTPException(status_code=401, detail="user no longer exists")
    return user


CurrentUser = Depends(current_user)
