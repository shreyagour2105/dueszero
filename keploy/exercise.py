"""Drive stable, synthetic HTTP traffic through a Keploy recording."""
import json
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

base = sys.argv[1]


def check(path: str, status: int, expected: dict) -> None:
    try:
        with urlopen(Request(base + path), timeout=3) as response:
            actual, body = response.status, json.load(response)
    except HTTPError as response:
        actual, body = response.code, json.load(response)
    assert (actual, body) == (status, expected), (path, actual, body)


for attempt in range(40):
    try:
        check("/api/v1/health", 200, {"status": "healthy", "service": "dueszero-backend"})
        break
    except (OSError, URLError):
        if attempt == 39:
            raise
        time.sleep(1)

for path in ("/api/v1/invoices", "/api/v1/cases", "/api/v1/approvals", "/api/v1/reports"):
    check(path, 401, {"detail": "authentication required"})
print("Sent 5 HTTP checks suitable for Keploy recording.")
