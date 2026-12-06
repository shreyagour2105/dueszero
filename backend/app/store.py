"""Persistent application state backed by SQLite or remote libSQL.

Every record is a JSON document scoped to an organisation (workspace).
All reads/writes take ``org_id`` so workspace isolation is enforced here,
not left to callers.
"""
from __future__ import annotations

import json
import logging
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, TYPE_CHECKING

from app.core.config import settings

if TYPE_CHECKING:
    from app.integrations.turso import RemoteConnection

TABLES = [
    "users", "buyers", "invoices", "payments", "documents", "cases",
    "events", "messages", "approvals", "evidence", "automations",
    "reports", "report_pdfs", "jobs", "integration_log", "eval_runs", "settings", "recovery_runs",
]
RECEIPTS_TABLE = "n8n_receipts"

_lock = threading.RLock()
_conn: sqlite3.Connection | RemoteConnection | None = None
_reader_lock = threading.Lock()
_reader_conn: sqlite3.Connection | RemoteConnection | None = None
_reader_path: str | None = None
_reader_remote = False
_read_committed = ContextVar("read_committed", default=False)
LOG = logging.getLogger("uvicorn.error")


class StoreBusy(RuntimeError):
    """Another database operation is holding the shared connection."""


@contextmanager
def serialized():
    """Serialize a synchronous read/modify/write operation within this process."""
    if not _lock.acquire(timeout=4):
        raise StoreBusy("Timed out waiting for a database operation")
    try:
        yield
    finally:
        _lock.release()


@contextmanager
def atomic():
    """Keep a group of dependent SQLite writes in one transaction."""
    with serialized():
        db = _db()
        if db.in_transaction:
            yield
            return
        started = time.monotonic()
        db.execute("BEGIN IMMEDIATE")
        try:
            yield
            db.commit()
        except BaseException:
            if db.in_transaction:
                db.rollback()
            raise
        finally:
            elapsed = time.monotonic() - started
            if elapsed > 1:
                LOG.info("Database write transaction took %.2fs", elapsed)


@contextmanager
def rollback_scope():
    """Run synchronous benchmark operations and discard their writes."""
    with serialized():
        db = _db()
        if not db.in_transaction:
            db.execute("BEGIN IMMEDIATE")
            try:
                yield
            finally:
                db.rollback()
            return

        db.execute("SAVEPOINT benchmark")
        try:
            yield
        finally:
            if db.in_transaction:
                db.execute("ROLLBACK TO benchmark")
                db.execute("RELEASE benchmark")


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_id() -> str:
    return uuid.uuid4().hex[:16]


def init(path: Optional[str] = None) -> None:
    """Open the configured database, or an explicitly supplied SQLite file."""
    global _conn, _reader_remote, _reader_path
    with serialized():
        close()
        remote = path is None and settings.DATABASE_BACKEND == "turso"
        if remote:
            from app.integrations import turso

            connection = turso.connect()
        else:
            local_path = path or settings.DATABASE_PATH
            if local_path != ":memory:":
                Path(local_path).parent.mkdir(parents=True, exist_ok=True)
            connection = sqlite3.connect(local_path, check_same_thread=False, isolation_level=None)

        try:
            if not remote:
                connection.execute("PRAGMA busy_timeout = 5000")
                connection.execute("PRAGMA journal_mode = WAL")
            schema = []
            for table in TABLES:
                storage_type = "BLOB" if table == report_pdfs.name else "TEXT"
                schema.extend((
                    f"CREATE TABLE IF NOT EXISTS {table} (id TEXT PRIMARY KEY, org_id TEXT, "
                    f"seq INTEGER, created_at TEXT, data {storage_type} NOT NULL)",
                    f"CREATE INDEX IF NOT EXISTS ix_{table}_org ON {table}(org_id)",
                ))
            schema.extend((
                f"CREATE INDEX IF NOT EXISTS ix_{jobs.name}_queue "
                f"ON {jobs.name}(json_extract(data, '$.status'), seq)",
                f"CREATE TABLE IF NOT EXISTS {RECEIPTS_TABLE} (event_id TEXT PRIMARY KEY, event TEXT NOT NULL, "
                "digest TEXT NOT NULL, expires_at INTEGER NOT NULL)",
                f"CREATE INDEX IF NOT EXISTS ix_{RECEIPTS_TABLE}_expiry ON {RECEIPTS_TABLE}(expires_at)",
            ))
            connection.executescript(";\n".join(schema) + ";")
            if remote:
                names = {row[0] for row in connection.execute("SELECT name FROM sqlite_master").fetchall()}
                if not set(TABLES + [RECEIPTS_TABLE]).issubset(names):
                    raise turso.StorageUnavailable("Turso schema initialization did not complete")
        except BaseException:
            connection.close()
            raise
        with _reader_lock:
            _conn = connection
            _reader_remote = remote
            _reader_path = None if remote or local_path == ":memory:" else local_path


def close() -> None:
    global _conn, _reader_conn, _reader_path, _reader_remote
    with serialized(), _reader_lock:
        if _reader_conn is not None:
            _reader_conn.close()
            _reader_conn = None
        _reader_path = None
        _reader_remote = False
        if _conn is not None:
            connection, _conn = _conn, None
            connection.close()


def _db() -> sqlite3.Connection | RemoteConnection:
    if _conn is None:
        init()
    return _conn  # type: ignore[return-value]


def accept_n8n_receipt(event_id: str, event: str, digest: str, expires_at: int, now: int) -> bool:
    """Record once across workers, and acknowledge only byte-identical retries."""
    with atomic():
        db = _db()
        db.execute(f"DELETE FROM {RECEIPTS_TABLE} WHERE expires_at < ?", (now,))
        db.execute(
            f"INSERT INTO {RECEIPTS_TABLE} VALUES (?, ?, ?, ?) ON CONFLICT(event_id) DO NOTHING",
            (event_id, event, digest, expires_at),
        )
        stored = db.execute(f"SELECT digest FROM {RECEIPTS_TABLE} WHERE event_id = ?", (event_id,)).fetchone()
        return stored[0] == digest


class Table:
    def __init__(self, name: str):
        assert name in TABLES
        self.name = name

    def insert(self, org_id: str, data: Dict[str, Any], id: Optional[str] = None) -> Dict[str, Any]:
        rec = dict(data)
        rec["id"] = id or new_id()
        rec["org_id"] = org_id
        rec.setdefault("created_at", now())
        with serialized():
            _db().execute(
                f"INSERT INTO {self.name}(id, org_id, seq, created_at, data) "
                f"SELECT ?, ?, COALESCE(MAX(seq), 0) + 1, ?, ? FROM {self.name}",
                (rec["id"], org_id, rec["created_at"], json.dumps(rec, default=str)),
            )
        return rec

    def get(self, id: str, org_id: Optional[str]) -> Optional[Dict[str, Any]]:
        rows = _read_rows(f"SELECT data FROM {self.name} WHERE id=?", (id,))
        if not rows:
            return None
        rec = json.loads(rows[0][0])
        if org_id is not None and rec.get("org_id") != org_id:
            return None  # workspace isolation
        return rec

    def list(self, org_id: Optional[str], **filters: Any) -> List[Dict[str, Any]]:
        q = f"SELECT data FROM {self.name}"
        args: List[Any] = []
        if org_id is not None:
            q += " WHERE org_id=?"
            args.append(org_id)
        q += " ORDER BY seq"
        rows = _read_rows(q, args)
        out = [json.loads(r[0]) for r in rows]
        for k, v in filters.items():
            out = [r for r in out if r.get(k) == v]
        return out

    def update(self, id: str, org_id: Optional[str], patch: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        with atomic():
            rec = self.get(id, org_id)
            if not rec:
                return None
            rec.update(patch)
            rec["updated_at"] = now()
            _db().execute(f"UPDATE {self.name} SET data=? WHERE id=?", (json.dumps(rec, default=str), id))
        return rec

    def delete(self, id: str, org_id: str) -> bool:
        with atomic():
            if not self.get(id, org_id):
                return False
            _db().execute(f"DELETE FROM {self.name} WHERE id=?", (id,))
        return True


users = Table("users")
buyers = Table("buyers")
invoices = Table("invoices")
payments = Table("payments")
documents = Table("documents")
cases = Table("cases")
events = Table("events")
messages = Table("messages")
approvals = Table("approvals")
evidence = Table("evidence")
automations = Table("automations")
reports = Table("reports")
integration_log = Table("integration_log")
eval_runs = Table("eval_runs")
settings_t = Table("settings")

recovery_runs = Table("recovery_runs")

jobs = Table("jobs")
report_pdfs = Table("report_pdfs")


def put_pdf(report_id: str, org: str, pdf: bytes) -> None:
    with serialized():
        _db().execute(f"INSERT INTO {report_pdfs.name}(id, org_id, data) VALUES (?, ?, ?)",
                      (report_id, org, pdf))


def get_pdf(report_id: str, org: str) -> bytes | None:
    rows = _read_rows(f"SELECT data FROM {report_pdfs.name} WHERE id=? AND org_id=?", (report_id, org))
    return bytes(rows[0][0]) if rows else None



def find_jobs(statuses: tuple[str, ...], *, org: str | None = None, kind: str | None = None,
              case_id: str | None = None, limit: int | None = None) -> list[dict]:
    placeholders = ",".join("?" for _ in statuses)
    sql = f"SELECT data FROM {jobs.name} WHERE json_extract(data, '$.status') IN ({placeholders})"
    params: list[Any] = list(statuses)
    if org is not None:
        sql += " AND org_id = ? AND json_extract(data, '$.kind') = ? AND json_extract(data, '$.case_id') IS ?"
        params.extend((org, kind, case_id))
    sql += " ORDER BY seq"
    if limit is not None:
        sql += " LIMIT ?"
        params.append(limit)
    with serialized():
        return [json.loads(row[0]) for row in _db().execute(sql, params).fetchall()]


@contextmanager
def committed_reads():
    """Read published data without waiting on the application writer."""
    token = _read_committed.set(True)
    try:
        yield
    finally:
        _read_committed.reset(token)


def _read_rows(query: str, params=()):
    global _reader_conn
    if _read_committed.get():
        if not _reader_lock.acquire(timeout=2):
            raise StoreBusy("Timed out waiting for the read connection")
        try:
            if _reader_conn is None:
                if _reader_remote:
                    from app.integrations import turso

                    _reader_conn = turso.connect()
                elif _reader_path is not None:
                    uri = Path(_reader_path).resolve().as_uri() + "?mode=ro"
                    _reader_conn = sqlite3.connect(uri, uri=True, check_same_thread=False, timeout=2)
            if _reader_conn is not None:
                return _reader_conn.execute(query, params).fetchall()
        finally:
            _reader_lock.release()
    # In-memory SQLite databases have no separate reader connection.
    with serialized():
        return _db().execute(query, params).fetchall()


def poll_job(user_id: str, org: str, job_id: str) -> tuple[bool, dict | None]:
    """Authenticate and read a committed job snapshot outside the writer lock."""
    query = (
        f"SELECT j.data FROM {users.name} u LEFT JOIN {jobs.name} j ON j.id = ? AND j.org_id = u.org_id "
        "WHERE u.id = ? AND u.org_id = ?"
    )
    with committed_reads():
        rows = _read_rows(query, (job_id, user_id, org))
    return (bool(rows), json.loads(rows[0][0]) if rows and rows[0][0] else None)
