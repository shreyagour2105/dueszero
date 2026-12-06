"""Payment repository implementation."""

from typing import List, Dict, Optional
from uuid import UUID
from decimal import Decimal
from datetime import date

from app.models.payment import Payment
from app.repositories.base import BaseRepository


class InMemoryPaymentRepository(BaseRepository):
    """In-memory implementation of Payment repository."""

    def __init__(self):
        self.payments: Dict[UUID, Payment] = {}
        self.next_id = 1

    def find_by_id(self, id: UUID) -> Optional[Payment]:
        return self.payments.get(id)

    def find_by_field(self, field: str, value: str) -> List[Payment]:
        if field == "reference_number":
            return [p for p in self.payments.values() if p.reference_number == value]
        elif field == "status":
            return [p for p in self.payments.values() if p.status == value]
        elif field == "buyer_id":
            return [p for p in self.payments.values() if p.buyer_id == UUID(value)]
        elif field == "invoice_id":
            return [p for p in self.payments.values() if p.invoice_id == UUID(value)]
        return []

    def find_by_ids(self, ids: List[UUID]) -> List[Payment]:
        return [self.payments[id] for id in ids if id in self.payments]

    def find_all(self) -> List[Payment]:
        return list(self.payments.values())

    def create(self, payment_data: dict) -> Payment:
        """Create a new payment."""
        # Validate required fields
        required_fields = ['organization_id', 'buyer_id', 'amount', 'payment_date', 'reference_number']
        for field in required_fields:
            if field not in payment_data:
                raise ValueError(f"Missing required field: {field}")

        payment = Payment(
            id=UUID(int=self.next_id),
            organization_id=UUID(payment_data['organization_id']),
            buyer_id=UUID(payment_data['buyer_id']),
            invoice_id=UUID(payment_data.get('invoice_id', 0)) if payment_data.get('invoice_id') else None,
            amount=Decimal(str(payment_data['amount'])),
            payment_date=date.fromisoformat(payment_data['payment_date']),
            reference_number=payment_data['reference_number'],
            status=payment_data.get('status', 'confirmed'),
            method=payment_data.get('method'),
            notes=payment_data.get('notes'),
            invoice_ids=payment_data.get('invoice_ids', []),
            source_document_id=UUID(payment_data.get('source_document_id', 0)) if payment_data.get('source_document_id') else None
        )

        self.payments[payment.id] = payment
        self.next_id += 1
        return payment

    def update(self, payment: Payment) -> Payment:
        """Update an existing payment."""
        if payment.id not in self.payments:
            raise ValueError(f"Payment {payment.id} not found")
        self.payments[payment.id] = payment
        return payment

    def delete(self, id: UUID) -> bool:
        """Delete a payment."""
        if id in self.payments:
            del self.payments[id]
            return True
        return False

    def search(self, query: str, filters: Optional[dict] = None) -> List[Payment]:
        """Search for payments."""
        results = self.find_all()
        if not query:
            return results

        # Simple search implementation
        query_lower = query.lower()
        filtered = []
        for payment in results:
            if (query_lower in payment.reference_number.lower() or
                query_lower in payment.buyer_id.__str__().lower() or
                (payment.invoice_id and query_lower in payment.invoice_id.__str__().lower())):
                filtered.append(payment)
        return filtered


class SupabasePaymentRepository(BaseRepository):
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

    def create(self, payment_data: dict) -> dict:
        # Implementation would use Supabase client
        pass

    def update(self, payment_data: dict) -> dict:
        # Implementation would use Supabase client
        pass

    def delete(self, id: UUID) -> bool:
        # Implementation would use Supabase client
        pass

    def search(self, query: str, filters: Optional[dict] = None) -> List[dict]:
        # Implementation would use Supabase client
        pass