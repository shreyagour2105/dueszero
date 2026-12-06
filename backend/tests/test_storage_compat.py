import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from app import store
from app.core.config import settings
from app.integrations import turso
from test_api import H, make_invoice

pytestmark = pytest.mark.storage_compat


def test_transaction_commit_savepoint_rollback_and_reopen(db):
    org = store.new_id()
    observer = (turso.connect() if settings.DATABASE_BACKEND == "turso"
                else sqlite3.connect(settings.DATABASE_PATH, isolation_level=None))
    count = f"SELECT COUNT(*) FROM {store.events.name} WHERE org_id=?"
    try:
        with store.atomic():
            persisted = store.events.insert(org, {"marker": "persisted"})
            with store.rollback_scope():
                with store.atomic():
                    store.events.insert(org, {"marker": "discarded by savepoint"})
                assert len(store.events.list(org)) == 2
            assert store.events.list(org) == [persisted]
            assert observer.execute(count, (org,)).fetchone()[0] == 0
        assert observer.execute(count, (org,)).fetchone()[0] == 1

        with pytest.raises(RuntimeError, match="abort test transaction"):
            with store.atomic():
                store.events.insert(org, {"marker": "discarded by rollback"})
                raise RuntimeError("abort test transaction")
        assert observer.execute(count, (org,)).fetchone()[0] == 1

        with store.rollback_scope():
            with store.atomic():
                store.events.insert(org, {"marker": "discarded by outer rollback scope"})
                assert len(store.events.list(org)) == 2
        assert observer.execute(count, (org,)).fetchone()[0] == 1

        store.init()
        assert store.events.list(org) == [persisted]
    finally:
        observer.close()


def test_concurrent_reconciliation_accepts_each_reference_once(client, auth):
    invoice = make_invoice(client, auth, amount="1000")
    workers = Barrier(3)

    def pay(reference):
        workers.wait(timeout=10)
        return client.post(f"{H}/payments", headers=auth, json={
            "invoice_id": invoice["id"], "amount": "100", "reference": reference,
            "payment_date": "2026-02-10",
        }).status_code

    with ThreadPoolExecutor(max_workers=3) as pool:
        codes = list(pool.map(pay, ["synthetic-ref-a", "synthetic-ref-a", "synthetic-ref-b"]))

    assert sorted(codes) == [201, 201, 422]
    store.init()
    current = client.get(f"{H}/invoices/{invoice['id']}", headers=auth).json()
    assert current["outstanding"] == "800.00"
    assert len(store.payments.list(invoice["org_id"], invoice_id=invoice["id"])) == 2
