"""Reconciliation Agent for matching invoices with payments."""

from decimal import Decimal
from typing import List, Dict, Optional, Tuple
from uuid import UUID
from datetime import date

from app.models.invoice import Invoice
from app.models.payment import Payment
from app.services.financial import (
    calculate_outstanding_balance,
    calculate_payment_schedule,
    detect_duplicate_payment,
    detect_overpayment
)


class ReconciliationAgent:
    """Agent responsible for matching invoices with payments and calculating outstanding balances."""

    def __init__(self, invoice_repository, payment_repository):
        self.invoice_repository = invoice_repository
        self.payment_repository = payment_repository

    def find_matching_payments(
        self,
        invoice_ids: List[UUID],
        payment_amount: Optional[Decimal] = None,
        reference_number: Optional[str] = None,
        buyer_id: Optional[UUID] = None
    ) -> List[Tuple[Invoice, Payment]]:
        """Find payments that match invoices based on amount, reference, or buyer."""
        matches = []
        invoices = self.invoice_repository.find_by_ids(invoice_ids)

        for invoice in invoices:
            # Find payments for this invoice
            payments = self.payment_repository.find_by_invoice_id(invoice.id)

            for payment in payments:
                # Check if payment amount matches invoice outstanding balance
                outstanding_balance = invoice.get_outstanding_balance()

                if payment_amount is not None:
                    if payment.amount == payment_amount:
                        matches.append((invoice, payment))
                else:
                    # Check by amount
                    if payment.amount == outstanding_balance:
                        matches.append((invoice, payment))

                    # Check by reference number if provided
                    if reference_number and payment.reference_number == reference_number:
                        matches.append((invoice, payment))

                    # Check by buyer ID if provided
                    if buyer_id and payment.buyer_id == buyer_id:
                        matches.append((invoice, payment))

        return matches

    def reconcile_invoice(
        self,
        invoice_id: UUID,
        payment_amount: Optional[Decimal] = None,
        reference_number: Optional[str] = None,
        buyer_id: Optional[UUID] = None
    ) -> Dict:
        """Reconcile an invoice with potential payments."""
        invoice = self.invoice_repository.find_by_id(invoice_id)
        if not invoice:
            raise ValueError(f"Invoice {invoice_id} not found")

        # Find matching payments
        matches = self.find_matching_payments(
            [invoice_id],
            payment_amount,
            reference_number,
            buyer_id
        )

        # Calculate outstanding balance
        outstanding_balance = calculate_outstanding_balance(
            invoice.amount,
            invoice.paid_amount
        )

        # Check for duplicate payments
        potential_duplicates = []
        for match in matches:
            _, payment = match
            if detect_duplicate_payment([payment], {
                "buyer_id": payment.buyer_id,
                "reference_number": payment.reference_number,
                "amount": payment.amount
            }):
                potential_duplicates.append(payment.id)

        # Check for overpayment
        overpayment_detected = False
        overpaid_amount = Decimal(0)
        for match in matches:
            _, payment = match
            overpaid, amount = detect_overpayment(invoice, payment.amount)
            if overpaid:
                overpayment_detected = True
                overpaid_amount = amount

        return {
            "invoice_id": str(invoice_id),
            "invoice_number": invoice.invoice_number,
            "outstanding_balance": str(outstanding_balance),
            "status": invoice.status,
            "matched_payments": [
                {
                    "payment_id": str(payment.id),
                    "amount": str(payment.amount),
                    "payment_date": str(payment.payment_date),
                    "reference_number": payment.reference_number,
                    "overpayment_detected": overpayment_detected,
                    "overpaid_amount": str(overpaid_amount) if overpaid_amount > 0 else "0"
                } for payment in matches
            ],
            "duplicate_payments": [str(pid) for pid in potential_duplicates],
            "status": invoice.status
        }

    def create_reconciliation_report(
        self,
        invoice_ids: List[UUID],
        as_of_date: Optional[date] = None
    ) -> Dict:
        """Create a comprehensive reconciliation report."""
        invoices = self.invoice_repository.find_by_ids(invoice_ids)
        payments = self.payment_repository.find_all()

        # Calculate key metrics
        total_outstanding = calculate_total_outstanding(invoices)
        total_overdue = calculate_overdue_amount(invoices)
        total_recovered = calculate_recovered_amount(payments)
        average_days_overdue = calculate_average_days_overdue(invoices, as_of_date)

        # Buyer ageing analysis
        buyer_ageing = {}
        for invoice in invoices:
            if invoice.status in ["overdue", "disputed"]:
                buyer = invoice.buyer_id
                if buyer not in buyer_ageing:
                    buyer_ageing[buyer] = {
                        "outstanding": str(invoice.get_outstanding_balance()),
                        "count": 0,
                        "total_days": 0
                    }
                buyer_ageing[buyer]["count"] += 1
                if invoice.get_outstanding_balance() > 0:
                    days_overdue = (as_of_date - invoice.due_date).days if invoice.due_date else 0
                    buyer_ageing[buyer]["total_days"] += days_overdue

        # Invoice ageing buckets
        ageing_buckets = calculate_aging_buckets(invoices, as_of_date)

        return {
            "total_invoices": len(invoices),
            "total_outstanding": str(total_outstanding),
            "total_overdue": str(total_overdue),
            "total_recovered": str(total_recovered),
            "average_days_overdue": average_days_overdue,
            "buyer_ageing": buyer_ageing,
            "invoice_ageing_buckets": {
                "0_30": str(buckets["0_30"]),
                "31_60": str(buckets["31_60"]),
                "61_90": str(buckets["61_90"]),
                "90_plus": str(buckets["90_plus"])
            },
            "reconciliation_needed": len([i for i in invoices if i.status in ["unpaid", "partially_paid", "overdue"]]),
            "reconciliation_completed": len([i for i in invoices if i.status == "paid"])
        }

    def validate_reconciliation(
        self,
        invoice_id: UUID,
        payment_amount: Decimal,
        reference_number: Optional[str] = None,
        buyer_id: Optional[UUID] = None
    ) -> Dict:
        """Validate reconciliation parameters."""
        invoice = self.invoice_repository.find_by_id(invoice_id)
        if not invoice:
            return {
                "valid": False,
                "error": "Invoice not found",
                "validation_error": "Invoice does not exist"
            }

        # Validate payment amount
        if payment_amount is not None and payment_amount <= 0:
            return {
                "valid": False,
                "error": "Invalid payment amount",
                "validation_error": "Payment amount must be positive"
            }

        # Validate reference number if provided
        if reference_number and not reference_number.strip():
            return {
                "valid": False,
                "error": "Invalid reference number",
                "validation_error": "Reference number cannot be empty"
            }

        # Validate buyer ID if provided
        if buyer_id and not isinstance(buyer_id, UUID):
            return {
                "valid": False,
                "error": "Invalid buyer ID",
                "validation_error": "Buyer ID must be a valid UUID"
            }

        return {
            "valid": True,
            "validation_error": None
        }