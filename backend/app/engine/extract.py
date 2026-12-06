"""Invoice field extraction from text/PDF. Pure parsing, no network."""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Dict, Optional

_MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()


def pdf_to_text(data: bytes) -> str:
    import fitz  # PyMuPDF
    with fitz.open(stream=data, filetype="pdf") as doc:
        return "\n".join(p.get_text() for p in doc)


def _date(s: str) -> Optional[str]:
    s = s.strip().rstrip(".")
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d %b %Y", "%d %B %Y", "%d-%b-%Y", "%b %d, %Y", "%B %d, %Y"):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            pass
    return None


def _grab(text: str, labels, pattern: str = r"([^\n\r]+)") -> Optional[str]:
    for lab in labels:
        m = re.search(rf"(?im)^\s*{lab}\s*[:\-]\s*{pattern}", text)
        if m:
            return m.group(1).strip()
    return None


def extract_invoice_fields(text: str) -> Dict[str, Any]:
    f: Dict[str, Any] = {}
    f["invoice_number"] = _grab(text, [r"invoice\s*(?:no\.?|number|#)", r"inv\s*no\.?"])
    d = _grab(text, [r"invoice\s*date", r"date\s*of\s*issue", r"issue\s*date", r"date"])
    f["issue_date"] = _date(d) if d else None
    d = _grab(text, [r"due\s*date", r"payment\s*due", r"pay\s*by"])
    f["due_date"] = _date(d) if d else None
    f["buyer_name"] = _grab(text, [r"bill(?:ed)?\s*to", r"buyer", r"customer", r"client"])
    f["buyer_gstin"] = None
    m = re.search(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b", text)
    if m:
        f["buyer_gstin"] = m.group(0)
    f["buyer_email"] = (re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", text) or [None])[0] if re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", text) else None
    f["buyer_domain"] = _grab(text, [r"buyer\s*(?:website|domain)", r"website"])
    amt = _grab(text, [r"(?:grand\s*)?total(?:\s*amount)?(?:\s*due)?", r"amount\s*due", r"invoice\s*(?:total|amount)"],
                r"(?:INR|Rs\.?|₹)?\s*([\d,]+(?:\.\d{1,2})?)")
    f["amount"] = amt.replace(",", "") if amt else None
    tax = _grab(text, [r"gst(?:\s*\(\d+%\))?", r"tax(?:\s*amount)?"], r"(?:INR|Rs\.?|₹)?\s*([\d,]+(?:\.\d{1,2})?)")
    f["tax_amount"] = tax.replace(",", "") if tax else None
    f["currency"] = "INR"
    required = ["invoice_number", "issue_date", "due_date", "buyer_name", "amount"]
    f["missing_fields"] = [k for k in required if not f.get(k)]
    f["confidence"] = round(1 - len(f["missing_fields"]) / len(required), 2)
    return f
