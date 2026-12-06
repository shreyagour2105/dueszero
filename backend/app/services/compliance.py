"""Compliance service for Indian MSME delayed payment assistance."""

from decimal import Decimal, ROUND_HALF_UP
from datetime import date, timedelta
from typing import List, Dict, Optional, Tuple
from uuid import UUID


class MSMEComplianceService:
    """
    Service for Indian MSME delayed payment compliance.

    References:
    - MSMED Act, 2006
    - MSME Samadhaan
    - Official RBI publications
    """

    def __init__(self, guidance_repo=None):
        self.guidance_repo = guidance_repo
        # Interest rate as per MSMED Act: 3x the Bank Rate notified by RBI
        # Current RBI Bank Rate is approx 6.75%, so interest is approx 20.25%
        self.rbi_bank_rate = Decimal("6.75")
        self.interest_multiplier = Decimal("3")

    def calculate_statutory_interest(
        self,
        principal_amount: Decimal,
        due_date: date,
        payment_date: Optional[date] = None,
        as_of_date: Optional[date] = None
    ) -> Dict:
        """
        Calculate statutory interest as per MSMED Act, 2006.

        Interest is calculated at 3x the Bank Rate from the date of completion
        of 45 days from the date of acceptance/deemed acceptance.
        """
        if as_of_date is None:
            as_of_date = date.today()

        effective_payment_date = payment_date or as_of_date

        # Statutory payment period is 45 days from acceptance
        statutory_due_date = due_date + timedelta(days=45)

        if effective_payment_date <= statutory_due_date:
            return {
                "interest_amount": Decimal("0.00"),
                "days_overdue": 0,
                "statutory_due_date": str(statutory_due_date),
                "interest_rate_p_a": str(self.rbi_bank_rate * self.interest_multiplier),
                "is_eligible": False
            }

        days_overdue = (effective_payment_date - statutory_due_date).days

        # Compound interest monthly as per MSMED Act
        monthly_rate = (self.rbi_bank_rate * self.interest_multiplier) / Decimal("100") / Decimal("12")
        num_months = days_overdue / 30.44  # Average month length

        # Formula: A = P(1 + r)^n
        total_amount = principal_amount * (1 + monthly_rate) ** Decimal(str(num_months))
        interest_amount = total_amount - principal_amount

        return {
            "interest_amount": str(interest_amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
            "days_overdue": days_overdue,
            "statutory_due_date": str(statutory_due_date),
            "interest_rate_p_a": str(self.rbi_bank_rate * self.interest_multiplier),
            "is_eligible": True,
            "legal_reference": "MSMED Act, 2006, Section 16"
        }

    def verify_enterprise_eligibility(
        self,
        enterprise_type: str,
        udyam_registration: Optional[str] = None
    ) -> Tuple[bool, str]:
        """Verify if the enterprise is eligible for MSMED Act benefits."""
        if enterprise_type.lower() not in ["micro", "small"]:
            return False, "Only Micro and Small enterprises are eligible for statutory interest remedies."

        if not udyam_registration:
            return True, "Eligible, but Udyam registration is highly recommended for enforcement."

        return True, "Eligible and verified with Udyam registration."

    def prepare_escalation_package(
        self,
        invoice_id: UUID,
        principal_amount: Decimal,
        interest_data: Dict,
        evidence_checklist: List[str]
    ) -> Dict:
        """Prepare a review-ready escalation package for MSME Samadhaan."""
        return {
            "application_type": "Delayed Payment Complaint",
            "statutory_reference": "MSMED Act, 2006",
            "claim_details": {
                "principal_amount": str(principal_amount),
                "interest_amount": interest_data["interest_amount"],
                "total_claim": str(principal_amount + Decimal(interest_data["interest_amount"])),
                "days_overdue": interest_data["days_overdue"]
            },
            "evidence_index": evidence_checklist,
            "instructions": [
                "Verify Udyam registration is active.",
                "Ensure written contract or PO is available.",
                "Verify proof of delivery (POD) is signed and dated.",
                "Check for any prior dispute communications from the buyer."
            ],
            "disclaimer": "This document is prepared for review purposes. Consult a legal professional before filing."
        }

    def get_official_guidance(self, topic: str) -> Optional[str]:
        """Retrieve verified official guidance on MSME delayed payments."""
        guidance = {
            "payment_terms": "As per Section 15 of MSMED Act, payment must be made within 45 days if terms are agreed in writing, or 15 days if no agreement exists.",
            "interest_liability": "Section 16 stipulates buyer is liable to pay compound interest at 3 times the Bank Rate notified by RBI.",
            "filing_complaint": "Complaints can be filed through MSME Samadhaan portal against any buyer (including government bodies and PSUs).",
            "dispute_resolution": "MSEFC (Micro and Small Enterprises Facilitation Council) acts as an arbitrator/mediator for recovery."
        }
        return guidance.get(topic)