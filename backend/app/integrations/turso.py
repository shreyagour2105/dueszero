"""Isolate blocking native libSQL calls with a per-operation deadline."""
from multiprocessing import get_context
from urllib.parse import urlsplit

from app.core.config import settings


class StorageUnavailable(RuntimeError):
    """The storage service was unable to complete an operation."""


def _worker(pipe, url, token):
    connection = None
    try:
        import libsql

        connection = libsql.connect(
            database=url, auth_token=token, isolation_level=None, _check_same_thread=False,
        )
        pipe.send((True, None, False))
        while True:
            operation, args = pipe.recv()
            try:
                result = getattr(connection, operation)(*args)
                if operation == "execute":
                    result = (result.fetchall() or []) if result.description else []
                else:
                    result = None
                pipe.send((True, result, connection.in_transaction))
            except Exception:
                pipe.send((False, None, connection.in_transaction))
    except (EOFError, BrokenPipeError):
        pass
    except Exception:
        pipe.send((False, None, False))
    finally:
        if connection is not None:
            connection.close()
        pipe.close()


class Rows:
    def __init__(self, rows):
        self._rows = iter(rows)

    def fetchone(self):
        return next(self._rows, None)

    def fetchall(self):
        return list(self._rows)


class RemoteConnection:
    def __init__(self, url, token):
        self._url = url
        self._token = token
        self._process = None
        self._pipe = None
        self.in_transaction = False
        self._start()

    def _start(self):
        ctx = get_context("spawn")
        parent, child = ctx.Pipe()
        process = ctx.Process(target=_worker, args=(child, self._url, self._token), daemon=True)
        try:
            process.start()
        except BaseException:
            parent.close()
            raise
        finally:
            child.close()
        self._pipe, self._process = parent, process
        try:
            self._receive()
        except BaseException:
            self.close()
            raise

    def _receive(self):
        if not self._pipe.poll(settings.TURSO_OPERATION_TIMEOUT):
            self.close()
            raise StorageUnavailable("Turso operation exceeded its deadline")
        ok, result, self.in_transaction = self._pipe.recv()
        if not ok:
            if not self.in_transaction:
                self.close()
            raise StorageUnavailable("Turso could not complete the database operation")
        return result

    def _call(self, operation, *args):
        try:
            if self._pipe is None:
                self._start()
            self._pipe.send((operation, args))
            return self._receive()
        except (OSError, EOFError) as exc:
            self.close()
            raise StorageUnavailable("Turso connection closed during an operation") from exc

    def execute(self, sql, params=()):
        return Rows(self._call("execute", sql, params))

    def executescript(self, sql):
        self._call("executescript", sql)

    def commit(self):
        self._call("commit")

    def rollback(self):
        if self._pipe is not None and self.in_transaction:
            self._call("rollback")

    def close(self):
        pipe, process = self._pipe, self._process
        self._pipe = self._process = None
        self.in_transaction = False
        if pipe is not None:
            pipe.close()
        if process is not None:
            if process.is_alive():
                process.terminate()
            process.join(timeout=0.5)
            if process.is_alive():
                process.kill()
                process.join(timeout=0.5)
            if not process.is_alive():
                process.close()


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
    return RemoteConnection(url, token)
