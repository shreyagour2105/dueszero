"""Dependency injection container for DuesZero backend."""

from typing import Dict, Any

from app.repositories.base import BaseRepository
from app.repositories.invoice import InMemoryInvoiceRepository
from app.repositories.payment import InMemoryPaymentRepository
from app.repositories.recovery_case import InMemoryRecoveryCaseRepository


class Logger:
    def info(self, msg: str) -> None:
        print(f"[INFO] {msg}")

    def warning(self, msg: str) -> None:
        print(f"[WARN] {msg}")

    def error(self, msg: str) -> None:
        print(f"[ERROR] {msg}")


class Storage:
    def __init__(self):
        self.data: Dict[str, Any] = {}

    def save(self, key: str, data: Any) -> bool:
        self.data[key] = data
        return True

    def get(self, key: str) -> Any:
        return self.data.get(key)


def get_logger() -> Logger:
    return Logger()


def get_storage() -> Storage:
    return Storage()


class Container:
    """Dependency injection container."""

    def __init__(self):
        self.invoice_repository: BaseRepository = InMemoryInvoiceRepository()
        self.payment_repository: BaseRepository = InMemoryPaymentRepository()
        self.recovery_case_repository: BaseRepository = InMemoryRecoveryCaseRepository()

        self.object_reculsive = {
            "invoice_repository": self.invoice_repository,
            "payment_repository": self.payment_repository,
            "recovery_case_repository": self.recovery_case_repository
        }

        self.agent_context = {
            "invoice_repository": self.invoice_repository,
            "payment_repository": self.payment_repository,
            "recovery_case_repository": self.recovery_case_repository,
            "logger": get_logger(),
            "storage": get_storage(),
        }

    def get_agent_context(self) -> Dict[str, Any]:
        """Get agent execution context."""
        return self.agent_context.copy()