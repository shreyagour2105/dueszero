"""Recovery case model for DuesZero application."""

from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional
from uuid import UUID


class RecoveryCase:
    STATES = [
        "created",
        "evidence_review",
        "awaiting_information",
        "verified",
        "recovery_planned",
        "follow_up_scheduled",
        "communication_sent",
        "awaiting_response",
        "negotiation",
        "disputed",
        "approval_required",
        "escalation_preparation",
        "resolved",
        "closed",
        "failed",
    ]

    ALLOWED_TRANSITIONS = {
        "created": ["evidence_review", "awaiting_information", "verified"],
        "evidence_review": ["awaiting_information", "verified", "recovery_planned"],
        "awaiting_information": ["evidence_review", "verified"],
        "verified": ["recovery_planned", "escalation_preparation"],
        "recovery_planned": ["follow_up_scheduled", "communication_sent"],
        "follow_up_scheduled": ["communication_sent", "awaiting_response"],
        "communication_sent": ["awaiting_response", "negotiation", "escalation_preparation"],
        "awaiting_response": ["negotiation", "escalation_preparation"],
        "negotiation": ["approval_required", "escalation_preparation", "resolved"],
        "disputed": ["evidence_review", "escalation_preparation", "resolved", "closed"],
        "approval_required": ["recovery_planned", "escalation_preparation", "resolved"],
        "escalation_preparation": ["resolved", "closed", "failed"],
        "resolved": ["closed"],
        "closed": [],
        "failed": [],
    }

    def __init__(
        self,
        id: UUID,
        organization_id: UUID,
        buyer_id: UUID,
        total_amount: Decimal,
        strategy: str,
        status: str = "created",
        current_step: Optional[str] = None,
        evidence_links: Optional[List[UUID]] = None,
        communication_history: Optional[List[str]] = None,
        payment_records: Optional[List[UUID]] = None,
        dispute_information: Optional[dict] = None,
        escalation_package: Optional[dict] = None,
        case_notes: Optional[str] = None,
        idempotency_key: Optional[str] = None,
        created_at: Optional[datetime] = None,
        updated_at: Optional[datetime] = None,
    ):
        if status not in self.STATES:
            raise ValueError(f"Invalid status: {status}. Must be one of {self.STATES}")

        self.id = id
        self.organization_id = organization_id
        self.buyer_id = buyer_id
        self.total_amount = total_amount
        self.strategy = strategy
        self.status = status
        self.current_step = current_step
        self.evidence_links = evidence_links or []
        self.communication_history = communication_history or []
        self.payment_records = payment_records or []
        self.dispute_information = dispute_information or {}
        self.escalation_package = escalation_package or {}
        self.case_notes = case_notes
        self.idempotency_key = idempotency_key
        self.created_at = created_at or datetime.now()
        self.updated_at = updated_at or datetime.now()

    def transition_to(self, new_status: str) -> bool:
        """Transition the case to a new status with validation."""
        if new_status not in self.STATES:
            raise ValueError(f"Invalid new status: {new_status}")

        allowed = self.ALLOWED_TRANSITIONS.get(self.status, [])
        if new_status not in allowed:
            raise ValueError(
                f"Invalid state transition from {self.status} to {new_status}. "
                f"Allowed transitions: {allowed}"
            )

        self.status = new_status
        self.updated_at = datetime.now()
        return True

    def add_evidence_link(self, evidence_id: UUID) -> None:
        """Add an evidence link to the case."""
        if evidence_id not in self.evidence_links:
            self.evidence_links.append(evidence_id)
            self.updated_at = datetime.now()

    def add_communication(self, communication_id: str) -> None:
        """Add a communication entry to the case history."""
        self.communication_history.append(communication_id)
        self.updated_at = datetime.now()

    def add_payment_record(self, payment_id: UUID) -> None:
        """Add a payment record to the case."""
        if payment_id not in self.payment_records:
            self.payment_records.append(payment_id)
            self.updated_at = datetime.now()

    def set_dispute_information(self, dispute_info: dict) -> None:
        """Set dispute information for the case."""
        self.dispute_information = dispute_info
        self.updated_at = datetime.now()

    def set_escalation_package(self, package: dict) -> None:
        """Set escalation package for the case."""
        self.escalation_package = package
        self.updated_at = datetime.now()

    def __repr__(self) -> str:
        return f"RecoveryCase(id={self.id}, status={self.status}, total={self.total_amount})"