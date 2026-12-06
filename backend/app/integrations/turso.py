"""Connect to a remote libSQL database using the optional Python driver."""
from urllib.parse import urlsplit

from app.core.config import settings


def connect():
    url = (settings.TURSO_DATABASE_URL or "").strip()
    parsed = urlsplit(url)
    loopback = (
        settings.ENVIRONMENT != "production" and parsed.scheme == "http"
        and parsed.hostname in {"localhost", "127.0.0.1", "::1"}
    )
    if (not parsed.hostname or parsed.username is not None or parsed.password is not None
            or parsed.query or parsed.fragment or parsed.path not in {"", "/"}
            or (parsed.scheme not in {"libsql", "https"} and not loopback)):
        raise RuntimeError("Set TURSO_DATABASE_URL to a remote libSQL HTTPS origin.")

    token = settings.TURSO_AUTH_TOKEN.get_secret_value() if settings.TURSO_AUTH_TOKEN else ""
    if not token.strip() and not loopback:
        raise RuntimeError("Set TURSO_AUTH_TOKEN for the remote libSQL database.")

    try:
        import libsql
    except ImportError as exc:
        raise RuntimeError("Install backend/requirements-turso.txt to use Turso storage.") from exc

    # The store holds its RLock across every operation, including transactions.
    return libsql.connect(
        database=url, auth_token=token, isolation_level=None, _check_same_thread=False,
    )
