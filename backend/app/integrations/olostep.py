"""Olostep client: retrieve public business evidence (web pages as markdown)."""
from __future__ import annotations

from typing import Any, Dict, Optional

import httpx
from urllib.parse import urlsplit

from app.core.config import settings
from app.integrations.provider_request import post


class OlostepClient:
    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or settings.OLOSTEP_API_KEY
        self.base_url = settings.OLOSTEP_BASE_URL.rstrip("/")

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    async def scrape(self, url: str) -> Dict[str, Any]:
        if not self.configured:
            raise ValueError("Olostep is not configured")
        target = urlsplit(url)
        if target.scheme not in {"http", "https"} or not target.hostname or target.username or target.password:
            raise ValueError("Olostep requires a public HTTP(S) URL without credentials")
        async with httpx.AsyncClient(timeout=settings.OLOSTEP_TIMEOUT) as c:
            r = await post(c, f"{self.base_url}/v1/scrapes", budget=min(settings.OLOSTEP_TIMEOUT, 12),
                             headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
                             json={"url_to_scrape": url, "formats": ["markdown"]})
            r.raise_for_status()
            j = r.json()
        res = j.get("result", {}) or {}
        metadata = res.get("page_metadata") or {}
        status = metadata.get("status_code")
        if isinstance(status, int) and status >= 400:
            raise ValueError(f"Olostep target returned HTTP {status}")
        markdown = res.get("markdown_content")
        if not isinstance(markdown, str) or not markdown.strip():
            raise ValueError("Olostep returned no markdown for the target")
        return {"url": url, "scrape_id": j.get("id"), "markdown": markdown[:6000],
                "page_title": metadata.get("title")}
