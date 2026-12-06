"""Financial calculation engine using Decimal for deterministic arithmetic."""

from decimal import Decimal, ROUND_HALF_UP
from datetime import date, timedelta
from typing import List, Tuple, Optional
from uuid import UUID

from app.models.invoice import Invoice


def calculate_outstanding_balance(
    total_amount: Decimal,
    paid_amount: Decimal
) -> Decimal:
    """Calculate outstanding balance deterministically using Decimal arithmetic."""
    if paid_amount > total_amount:
        return Decimal(0)
    return (total_amount - paid_amount).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def calculate_aging_buckets(
    invoices: List[Invoice],
    as_of_date: Optional[date] = None
) -> dict:
    """Calculate invoice ageing buckets (0-30, 31-60, 61-90, 90+ days overdue)."""
    if as_of_date is None:
        as_of_date = date.today()

    buckets = {
        "0_30": Decimal(0),
        "31_60": Decimal(0),
        "61_90": Decimal(0),
        "90_plus": Decimal(0),
    }

    for invoice in invoices:
        if invoice.status in ["paid", "cancelled"]:
            continue
        if invoice.status == "disputed":
            continue

        outstanding = invoice.get_outstanding_balance()
        if outstanding <= 0:
            continue

        days_overdue = (as_of_date - invoice.due_date).days

        if days_overdue <= 0:
            continue  # Not overdue yet
        elif days_overdue <= 30:
            buckets["0_30"] += outstanding
        elif days_overdue <= 60:
            buckets["31_60"] += outstanding
        elif days_overdue <= 90:
            buckets["61_90"] += outstanding
        else:
            buckets["90_plus"] += outstanding

    return buckets


def calculate_total_outstanding(invoices: List[Invoice]) -> Decimal:
    """Calculate total outstanding across all invoices."""
    total = Decimal(0)
    for invoice in invoices:
        if invoice.status in ["paid", "cancelled"]:
            continue
        outstanding = invoice.get_outstanding_balance()
        if outstanding > 0:
            total += outstanding
    return total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def calculate_overdue_amount(invoices: List[Invoice]) -> Decimal:
    """Calculate total overdue amount."""
    total = Decimal(0)
    today = date.today()
    for invoice in invoices:
        if invoice.status in ["paid", "cancelled", "disputed"]:
            continue
        outstanding = invoice.get_outstanding_balance()
        if outstanding <= 0:
            continue
        if today > invoice.due_date:
            total += outstanding
    return total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def calculate_recovered_amount(payments: List[dict]) -> Decimal:
    """Calculate confirmed recovered amount from payment records."""
    total = Decimal(0)
    for payment in payments:
        if payment.get("status") == "confirmed":
            amount = Decimal(str(payment.get("amount", 0)))
            total += amount
    return total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def calculate_average_days_overdue(
    invoices: List[Invoice],
    as_of_date: Optional[date] = None
) -> float:
    """Calculate average days overdue for overdue invoices."""
    if as_of_date is None:
        as_of_date = date.today()

    total_days = 0
    count = 0
    for invoice in invoices:
        if invoice.status not in ["overdue", "disputed"]:
            continue
        outstanding = invoice.get_outstanding_balance()
        if outstanding <= 0:
            continue
        days_overdue = (as_of_date - invoice.due_date).days
        if days_overdue > 0:
            total_days += days_overdue
            count += 1

    if count == 0:
        return 0.0
    return round(total_days / count, 1)


def validate_invoice_totals(
    invoice_total: Decimal,
    tax_amount: Optional[Decimal],
    paid_amount: Decimal
) -> Tuple[bool, List[str]]:
    """Validate invoice totals are consistent."""
    errors = []

    if invoice_total <= 0:
        errors.append("Invoice total must be positive")

    if tax_amount is not None and tax_amount < 0:
        errors.append("Tax amount cannot be negative")

    if paid_amount < 0:
        errors.append("Paid amount cannot be negative")

    if paid_amount > invoice_total:
        errors.append("Paid amount cannot exceed invoice total")

    return len(errors) == 0, errors


def calculate_payment_schedule(
    total_outstanding: Decimal,
    num_installments: int,
    start_date: date,
    interval_days: int = 30
) -> List[dict]:
    """Calculate a payment schedule for a repayment plan."""
    if num_installments <= 0:
        raise ValueError("Number of installments must be positive")

    if total_outstanding <= 0:
        raise ValueError("Total outstanding must be positive")

    base_amount = (total_outstanding / num_installments).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )

    # Distribute rounding remainder to the first installment
    remainder = total_outstanding - (base_amount * num_installments)

    schedule = []
    current_date = start_date

    for i in range(num_installments):
        amount = base_amount
        if i == 0:
            amount += remainder
        schedule.append({
            "installment": i + 1,
            "amount": amount,
            "due_date": current_date,
        })
        current_date += timedelta(days=interval_days)

    # Validate schedule sums correctly
    schedule_total = sum(item["amount"] for item in schedule)
    if schedule_total != total_outstanding:
        # Adjust last installment
        schedule[-1]["amount"] = total_outstanding - sum(
            item["amount"] for item in schedule[:-1]
        )

    return schedule


def detect_duplicate_payment(
    payments: List[dict],
    new_payment: dict
) -> bool:
    """Detect if a payment is a potential duplicate."""
    for payment in payments:
        if (
            payment.get("buyer_id") == new_payment.get("buyer_id")
            and payment.get("reference_number") == new_payment.get("reference_number")
            and Decimal(str(payment.get("amount", 0))) == Decimal(str(new_payment.get("amount", 0)))
        ):
            return True
    return False


def detect_overpayment(
    invoice: Invoice,
    additional_payment: Decimal
) -> Tuple[bool, Optional[Decimal]]:
    """Detect if a payment would overpay an invoice."""
    outstanding = invoice.get_outstanding_balance()
    if additional_payment > outstanding:
        overpaid_amount = additional_payment - outstanding
        return True, overpaid_amount
    return False, None