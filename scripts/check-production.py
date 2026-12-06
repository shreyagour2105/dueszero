"""Check a deployed frontend/backend pair without creating an account or sending events."""
import sys
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

front, api = (value.rstrip("/") for value in sys.argv[1:])

for origin in (front, api):
    parsed = urlsplit(origin)
    if parsed.scheme != "https" or not parsed.hostname or parsed.path:
        raise SystemExit("Provide frontend and backend HTTPS origins.")


def fetch(origin, path, method="GET", headers=None):
    request = Request(origin + path, method=method, headers=headers or {})
    try:
        with urlopen(request, timeout=15) as response:
            return response.status, response.headers
    except HTTPError as error:
        return error.code, error.headers


assert fetch(front, "/")[0] == 200
assert fetch(api, "/health")[0] == 200
status, headers = fetch(api, "/api/v1/invoices", headers={"Origin": front})
assert status == 401
assert headers["access-control-allow-origin"] == front
status, headers = fetch(api, "/api/v1/invoices", "OPTIONS", {
    "Origin": front, "Access-Control-Request-Method": "GET",
    "Access-Control-Request-Headers": "authorization",
})
assert status == 200
assert headers["access-control-allow-origin"] == front
assert "authorization" in headers["access-control-allow-headers"].lower()
print("Public origins, HTTPS health, bearer authentication requirement and CORS verified.")
