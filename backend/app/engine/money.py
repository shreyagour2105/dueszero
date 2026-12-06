"""Deterministic money and statutory-interest helpers (Decimal only)."""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict

Q = Decimal("0.01")
# MSMED Act s.16: compound interest with monthly rests at 3x the RBI Bank Rate.
# The Bank Rate is configurable because it changes; default is an assumption
# documented in the UI and report.
DEFAULT_BANK_RATE = Decimal("6.75")


def D(v: Any) -> Decimal:
    value = v if isinstance(v, Decimal) else Decimal(str(v).replace(",", "").replace("₹", "").strip())
    if not value.is_finite():
        raise ValueError("amount must be finite")
    return value


def q(v: Decimal) -> Decimal:
    return v.quantize(Q, rounding=ROUND_HALF_UP)


def inr(v: Any) -> str:
    """Indian digit grouping: 120000 -> ₹1,20,000.00"""
    d = q(D(v))
    sign = "-" if d < 0 else ""
    whole, frac = f"{abs(d):.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        whole = ",".join(parts + [tail])
    return f"{sign}₹{whole}.{frac}"


def parse_date(v: Any) -> date:
    if isinstance(v, date):
        return v
    return date.fromisoformat(str(v)[:10])


def msmed_interest(principal: Any, issue_date: Any, due_date: Any, as_of: Any = None,
                   bank_rate: Decimal = DEFAULT_BANK_RATE) -> Dict[str, Any]:
    """Statutory interest on an overdue principal.

    Appointed day = agreed due date, capped at 45 days after acceptance
    (issue date used as the acceptance proxy). Interest accrues beyond it.
    """
    p = q(D(principal))
    issue, due = parse_date(issue_date), parse_date(due_date)
    as_of_d = parse_date(as_of) if as_of else date.today()
    appointed = min(due, issue + timedelta(days=45))
    rate_pa = bank_rate * 3
    days = (as_of_d - appointed).days
    if days <= 0 or p <= 0:
        return {"interest": "0.00", "days": 0, "appointed_day": str(appointed),
                "rate_pa": str(rate_pa), "eligible": False,
                "basis": "MSMED Act 2006 s.15-16; compound, monthly rests"}
    months = Decimal(days) / Decimal("30.4375")
    monthly = rate_pa / Decimal(100) / Decimal(12)
    # integer months compound, fractional month simple (avoids Decimal power with fractional exponent)
    whole = int(months)
    amt = p * (1 + monthly) ** whole
    amt = amt * (1 + monthly * (months - whole))
    return {"interest": str(q(amt - p)), "days": days, "appointed_day": str(appointed),
            "rate_pa": str(rate_pa), "eligible": True,
            "basis": "MSMED Act 2006 s.15-16; compound, monthly rests"}
