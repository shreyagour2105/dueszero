import json

import httpx
import pytest

from app.integrations.olostep import OlostepClient


@pytest.mark.parametrize("target_status", [200, 404])
async def test_olostep_scrape_contract(monkeypatch, target_status):
    url = "https://example.com"

    def handle(request):
        assert request.url.path == "/v1/scrapes"
        assert request.headers["authorization"] == "Bearer fake-test-key"
        assert json.loads(request.content) == {"url_to_scrape": url, "formats": ["markdown"]}
        return httpx.Response(200, json={
            "id": "scrape_test",
            "result": {
                "markdown_content": "# Example Domain",
                "page_metadata": {"title": "Example Domain", "status_code": target_status},
            },
        })

    async_client = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: async_client(
        transport=httpx.MockTransport(handle), **kwargs,
    ))
    client = OlostepClient(api_key="fake-test-key")
    if target_status == 404:
        with pytest.raises(ValueError, match="target returned HTTP 404"):
            await client.scrape(url)
    else:
        assert await client.scrape(url) == {
            "url": url, "scrape_id": "scrape_test", "markdown": "# Example Domain",
            "page_title": "Example Domain",
        }


def test_crustdata_buyer_lookup_normalizes_and_reuses_provider_result(monkeypatch, tmp_path):
    from app.core.config import settings
    from app.integrations.crustdata_buyer import CrustdataBuyerService

    requests = []

    def handle(request):
        requests.append(request)
        assert request.url.path == "/company/enrich"
        assert request.headers["x-api-version"] == settings.CRUSTDATA_API_VERSION
        assert json.loads(request.content)["names"] == ["Example Co"]
        return httpx.Response(200, json=[{"matches": [{
            "confidence_score": 1.0,
            "company_data": {
                "crustdata_company_id": 42,
                "basic_info": {"name": "Example Co", "industry": "Manufacturing",
                               "headquarters": {"city": "Mumbai", "country": "India"}},
            },
        }]}])

    real_client = httpx.Client
    monkeypatch.setattr(settings, "CRUSTDATA_API_KEY", "fake-test-key")
    monkeypatch.setattr(httpx, "Client", lambda **kwargs: real_client(
        transport=httpx.MockTransport(handle), **kwargs,
    ))
    service = CrustdataBuyerService()
    service.cache_dir = tmp_path
    result = service.verify_company_match("Example Co", expected_location="India")
    assert result["confidence"] == 75
    assert result["best_match"]["crustdata_id"] == 42
    assert service.get_company_industry_location("Example Co")["industry"] == "Manufacturing"
    assert len(requests) == 1


@pytest.mark.parametrize("accepted", [True, False])
async def test_n8n_signed_event_requires_matching_acknowledgment(monkeypatch, accepted):
    import hashlib
    import hmac

    from app.core.config import settings
    from app.integrations import n8n

    monkeypatch.setattr(settings, "N8N_BASE_URL", "https://example.com")
    monkeypatch.setattr(settings, "N8N_WEBHOOK_SECRET", "test-secret")

    def handle(request):
        signed = json.loads(request.content)["signed"]
        assert hmac.compare_digest(request.headers["x-dueszero-signature"],
                                   hmac.new(b"test-secret", signed.encode(), hashlib.sha256).hexdigest())
        packet = json.loads(signed)
        assert request.url.path == "/webhook/dueszero-case.disputed"
        assert packet["event"] == "case.disputed"
        assert packet["payload"] == {"case_id": "case-test"}
        return httpx.Response(200, json={"accepted": True, "event_id": packet["event_id"] if accepted else "wrong"})

    client = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: client(
        transport=httpx.MockTransport(handle), **kwargs,
    ))
    assert (await n8n.trigger("case.disputed", {"case_id": "case-test"}))["ok"] is accepted


@pytest.mark.storage_compat
def test_n8n_receipt_rejects_tampering_stale_events_and_conflicting_replays(client, monkeypatch):
    import hmac
    import time
    import uuid

    from app import store
    from app.core.config import settings

    monkeypatch.setattr(settings, "N8N_WEBHOOK_SECRET", "fixture-key")
    packet = {"event": "case.disputed", "event_id": str(uuid.uuid4()),
              "sent_at": int(time.time()), "payload": {"case_id": "synthetic"}}
    signed = json.dumps(packet)
    path = "/api/v1/integrations/n8n/receipts/case.disputed"

    def post(message, *, sign=None, route=path):
        signature = hmac.digest(b"fixture-key", (sign or message).encode(), "sha256").hex()
        return client.post(route, json={"signed": message}, headers={"x-dueszero-signature": signature})

    ack = {"accepted": True, "event_id": packet["event_id"]}
    assert post(signed.replace("synthetic", "tampered"), sign=signed).status_code == 401
    assert post(signed, route=path.replace("case.disputed", "approval.requested")).status_code == 401
    assert post(json.dumps({**packet, "sent_at": packet["sent_at"] - 301})).status_code == 401
    assert post(signed).json() == ack
    store.init()
    assert post(signed).json() == ack
    assert post(json.dumps({**packet, "payload": {}})).status_code == 409


@pytest.mark.parametrize(("code", "attempts"), [(400, 1), (429, 2), (503, 2)])
async def test_provider_retries_transient_http_only(code, attempts):
    from app.integrations.provider_request import post

    requests = []

    def handle(request):
        requests.append(request)
        return httpx.Response(code)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        with pytest.raises(httpx.HTTPStatusError):
            await post(client, "https://provider.example/test", budget=2)
    assert len(requests) == attempts


async def test_independent_evidence_runs_concurrently_and_degrades(client, auth, monkeypatch):
    import asyncio

    from app import store
    from app.engine import recovery
    from test_api import H, make_invoice

    invoice = make_invoice(client, auth)
    org, case_id = invoice["org_id"], invoice["case_id"]
    case = store.cases.get(case_id, org)
    store.buyers.update(case["buyer_id"], org, {"domain": "example.com"})
    scrape_started = asyncio.Event()

    class Crustdata:
        configured = True

        async def enrich_company(self, **_):
            await asyncio.wait_for(scrape_started.wait(), timeout=1)
            raise TimeoutError

    class Olostep:
        configured = True

        async def scrape(self, url):
            assert url == "https://example.com"
            scrape_started.set()
            return {"markdown": "Synthetic evidence", "url": url}

    monkeypatch.setattr(recovery, "get_crustdata_client", Crustdata)
    monkeypatch.setattr(recovery, "OlostepClient", Olostep)
    outcome = await recovery.InvestigationAgent.investigate(org, case)
    assert outcome["crustdata"]["status"] == "error"
    assert outcome["olostep"]["status"] == "ok"
    assert client.get(f"{H}/invoices/{invoice['id']}", headers=auth).json()["outstanding"] == invoice["outstanding"]
