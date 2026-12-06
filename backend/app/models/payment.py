"""Payment model for DuesZero application."""

from datetime import date
from decimal import Decimal
from typing import List, Optional
from uuid import UUID


class Payment:
    def __init__(
        self,
        id: UUID,
        organization_id: UUID,
        buyer_id: UUID,
        invoice_id: Optional[UUID],
        amount: Decimal,
        payment_date: date,
        reference_number: str,
        status: str = "confirmed",
        method: Optional[str] = None,
        notes: Optional[str] = None,
        invoice_ids: Optional[List[UUID]] = None,
        source_document_id: Optional[UUID] = None,
    ):
        self.id = id
        self.organization_id = organization_id
        self.buyer_id = buyer_id
        self.invoice_id = invoice_id
        self.amount = amount
        self.payment_date = payment_date
        self.reference_number = reference_number
        self.status = status
        self.method = method
        self.notes = notes
        self.invoice_ids = invoice_ids or []
        self.source_document_id = source_document_id

    def __repr__(self) -> str:
        return f"Payment(id={self.id}, amount={self.amount}, status={self.status})"