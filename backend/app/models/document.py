"""Document model for DuesZero application."""

from datetime import date, datetime
from typing import List, Optional
from uuid import UUID
from decimal import Decimal
from enum import Enum


class DocumentCategory(str, Enum):
    INVOICE = "invoice"
    PURCHASE_ORDER = "purchase_order"
    CONTRACT = "contract"
    DELIVERY_PROOF = "delivery_proof"
    CORRESPONDENCE = "correspondence"
    PAYMENT_RECEIPT = "payment_receipt"
    BANK_STATEMENT = "bank_statement"
    OTHER = "other"


class DocumentStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    REVIEW_REQUIRED = "review_required"


class Document:
    def __init__(
        self,
        id: UUID,
        organization_id: UUID,
        file_path: str,
        file_name: str,
        file_type: str,
        category: DocumentCategory,
        status: DocumentStatus = DocumentStatus.PENDING,
        extracted_data: Optional[dict] = None,
        confidence_score: Optional[float] = None,
        source_page: Optional[int] = None,
        metadata: Optional[dict] = None,
        created_at: Optional[datetime] = None,
        updated_at: Optional[datetime] = None,
    ):
        self.id = id
        self.organization_id = organization_id
        self.file_path = file_path
        self.file_name = file_name
        self.file_type = file_type
        self.category = category
        self.status = status
        self.extracted_data = extracted_data or {}
        self.confidence_score = confidence_score
        self.source_page = source_page
        self.metadata = metadata or {}
        self.created_at = created_at or datetime.now()
        self.updated_at = updated_at or datetime.now()

    def mark_as_processed(self) -> None:
        """Mark document as processed successfully."""
        self.status = DocumentStatus.COMPLETED
        self.updated_at = datetime.now()

    def mark_as_failed(self) -> None:
        """Mark document as failed processing."""
        self.status = DocumentStatus.FAILED
        self.updated_at = datetime.now()

    def mark_as_review_required(self) -> None:
        """Mark document as requiring manual review."""
        self.status = DocumentStatus.REVIEW_REQUIRED
        self.updated_at = datetime.now()

    def __repr__(self) -> str:
        return f"Document(id={self.id}, name={self.file_name}, status={self.status})"