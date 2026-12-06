"""Invoice model for DuesZero application."""

from datetime import date
from decimal import Decimal
from typing import Optional, List
from uuid import UUID

class Invoice:
    def __init__(
        self,
        id: UUID,
        organization_id: UUID,
        buyer_id: UUID,
        invoice_number: str,
        amount: Decimal,
        paid_amount: Decimal,
        currency: str,
        issue_date: date,
        due_date: date,
        status: str = "draft",
        source_document_id: Optional[UUID] = None,
        verification_status: str = "unverified",
        invoice_terms: Optional[str] = None,
        tax_amount: Optional[Decimal] = None,
    ):
        self.id = id
        self.organization_id = organization_id
        self.buyer_id = buyer_id
        self.invoice_number = invoice_number
        self.amount = amount
        self.paid_amount = paid_amount
        self.currency = currency
        self.issue_date = issue_date
        self.due_date = due_date
        self.status = status
        self.source_document_id = source_document_id
        self.verification_status = verification_status
        self.invoice_terms = invoice_terms
        self.tax_amount = tax_amount

    def get_outstanding_balance(self) -> Decimal:
        """Calculate outstanding balance deterministically."""
        if self.status in ["paid", "cancelled"]:
            return Decimal(0)
        return self.amount - self.paid_amount

    def mark_as_paid(self, payment_amount: Decimal, payment_date: date) -> None:
        """Mark invoice as paid with validation."""
        if payment_amount <= 0:
            raise ValueError("Payment amount must be positive")

        if payment_amount > self.amount:
            raise ValueError("Payment amount cannot exceed invoice amount")

        if self.status == "paid":
            raise ValueError("Invoice is already paid")

        if self.status == "cancelled":
            raise ValueError("Cannot pay a cancelled invoice")

        self.paid_amount += payment_amount
        self.status = "paid" if self.paid_amount >= self.amount else "partially_paid"
        # Note: Payment recording would be a separate event in the system

    def mark_as_disputed(self) -> None:
        """Mark invoice as disputed."""
        if self.status in ["paid", "cancelled"]:
            raise ValueError("Cannot dispute a paid or cancelled invoice")
        self.status = "disputed"

    def mark_as_overdue(self) -> None:
        """Mark invoice as overdue based on due date."""
        if self.status in ["paid", "cancelled", "disputed"]:
            return
        if date.today() > self.due_date:
            self.status = "overdue"

    def __repr__(self) -> str:
        return f"Invoice(id={self.id}, number={self.invoice_number}, status={self.status})"