"""Invoice repository implementation."""

from typing import List, Dict, Optional
from uuid import UUID
from decimal import Decimal
from datetime import date

from app.models.invoice import Invoice
from app.repositories.base import BaseRepository


class InMemoryInvoiceRepository(BaseRepository):
    """In-memory implementation of Invoice repository."""

    def __init__(self):
        self.invoices: Dict[UUID, Invoice] = {}
        self.next_id = 1

    def find_by_id(self, id: UUID) -> Optional[Invoice]:
        return self.invoices.get(id)

    def find_by_field(self, field: str, value: str) -> List[Invoice]:
        if field == "invoice_number":
            return [inv for inv in self.invoices.values() if inv.invoice_number == value]
        elif field == "status":
            return [inv for inv in self.invoices.values() if inv.status == value]
        elif field == "buyer_id":
            return [inv for inv in self.invoices.values() if inv.buyer_id == UUID(value)]
        return []

    def find_by_ids(self, ids: List[UUID]) -> List[Invoice]:
        return [self.invoices[id] for id in ids if id in self.invoices]

    def find_all(self) -> List[Invoice]:
        return list(self.invoices.values())

    def create(self, invoice_data: dict) -> Invoice:
        """Create a new invoice."""
        # Validate required fields
        required_fields = ['organization_id', 'buyer_id', 'invoice_number', 'amount', 'currency', 'issue_date', 'due_date']
        for field in required_fields:
            if field not in invoice_data:
                raise ValueError(f"Missing required field: {field}")

        # Create invoice
        invoice = Invoice(
            id=UUID(int=self.next_id),
            organization_id=UUID(invoice_data['organization_id']),
            buyer_id=UUID(invoice_data['buyer_id']),
            invoice_number=invoice_data['invoice_number'],
            amount=Decimal(str(invoice_data['amount'])),
            paid_amount=Decimal(str(invoice_data.get('paid_amount', 0))),
            currency=invoice_data['currency'],
            issue_date=date.fromisoformat(invoice_data['issue_date']),
            due_date=date.fromisoformat(invoice_data['due_date']),
            status=invoice_data.get('status', 'draft'),
            source_document_id=UUID(invoice_data.get('source_document_id', 0)) if invoice_data.get('source_document_id') else None,
            verification_status=invoice_data.get('verification_status', 'unverified'),
            invoice_terms=invoice_data.get('invoice_terms'),
            tax_amount=Decimal(str(invoice_data.get('tax_amount', 0))),
        )

        self.invoices[invoice.id] = invoice
        self.next_id += 1
        return invoice

    def update(self, invoice: Invoice) -> Invoice:
        """Update an existing invoice."""
        if invoice.id not in self.invoices:
            raise ValueError(f"Invoice {invoice.id} not found")
        self.invoices[invoice.id] = invoice
        return invoice

    def delete(self, id: UUID) -> bool:
        """Delete an invoice."""
        if id in self.invoices:
            del self.invoices[id]
            return True
        return False

    def search(self, query: str, filters: Optional[Dict] = None) -> List[Invoice]:
        """Search for invoices."""
        results = self.find_all()
        if not query:
            return results

        # Simple search implementation
        query_lower = query.lower()
        filtered = []
        for invoice in results:
            if (query_lower in invoice.invoice_number.lower() or
                query_lower in invoice.buyer_id.__str__().lower() or
                query_lower in invoice.currency.lower()):
                filtered.append(invoice)
        return filtered


class SupabaseInvoiceRepository(BaseRepository):
    """Supabase-based implementation (to be implemented)."""
    def find_by_id(self, id: UUID) -> Optional[dict]:
        # Implementation would use Supabase client
        pass

    def find_by_field(self, field: str, value: str) -> List[dict]:
        # Implementation would use Supabase client
        pass

    def find_by_ids(self, ids: List[UUID]) -> List[dict]:
        # Implementation would use Supabase client
        pass

    def find_all(self) -> List[dict]:
        # Implementation would use Supabase client
        pass

    def create(self, invoice_data: dict) -> dict:
        # Implementation would use Supabase client
        pass

    def update(self, invoice_data: dict) -> dict:
        # Implementation would use Supabase client
        pass

    def delete(self, id: UUID) -> bool:
        # Implementation would use Supabase client
        pass

    def search(self, query: str, filters: Optional[dict] = None) -> List[dict]:
        # Implementation would use Supabase client
        pass