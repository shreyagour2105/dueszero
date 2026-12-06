"""Crustdata client (company enrichment API, version-pinned)."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

import httpx

from app.core.config import settings
from app.integrations.provider_request import post


class CrustdataClient:
    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or settings.CRUSTDATA_API_KEY
        self.base_url = settings.CRUSTDATA_BASE_URL.rstrip("/")

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    def _headers(self) -> Dict[str, str]:
        return {"authorization": f"Bearer {self.api_key}", "content-type": "application/json",
                "x-api-version": settings.CRUSTDATA_API_VERSION}

    def _enrichment_payload(self, domain, name, fields, company_id=None):
        if not self.configured:
            raise ValueError("Crustdata is not configured")
        identifiers = {
            "domains": domain,
            "names": name,
            "crustdata_company_ids": company_id,
        }
        payload = {key: [value] for key, value in identifiers.items() if value}
        if len(payload) != 1:
            raise ValueError("provide exactly one domain, company name, or company ID")
        return {**payload, "fields": fields or ["basic_info", "headcount", "funding"]}

    @staticmethod
    def _company_result(response: httpx.Response) -> Dict[str, Any]:
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, list):
            raise ValueError("Crustdata returned an unexpected company enrichment response")
        return {"data": data, "credits_used": response.headers.get("X-Credits-Used")}

    async def enrich_company(self, domain: Optional[str] = None, name: Optional[str] = None,
                             fields: Optional[List[str]] = None) -> Dict[str, Any]:
        body = self._enrichment_payload(domain, name, fields)
        async with httpx.AsyncClient(timeout=settings.CRUSTDATA_TIMEOUT) as client:
            response = await post(client, f"{self.base_url}/company/enrich",
                                  budget=min(settings.CRUSTDATA_TIMEOUT, 12), headers=self._headers(), json=body)
        return self._company_result(response)

    def enrich_company_sync(self, *, name: Optional[str] = None, company_id: Optional[int] = None,
                            fields: Optional[List[str]] = None) -> Dict[str, Any]:
        body = self._enrichment_payload(None, name, fields, company_id)
        with httpx.Client(timeout=settings.CRUSTDATA_TIMEOUT) as client:
            response = client.post(f"{self.base_url}/company/enrich", headers=self._headers(), json=body)
        return self._company_result(response)


def get_crustdata_client() -> CrustdataClient:
    return CrustdataClient()
