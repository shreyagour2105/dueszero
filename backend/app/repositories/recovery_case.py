"""Recovery case repository implementation."""

from typing import List, Dict, Optional
from uuid import UUID
from datetime import datetime
from decimal import Decimal

from app.models.recovery_case import RecoveryCase
from app.repositories.base import BaseRepository


class InMemoryRecoveryCaseRepository(BaseRepository):
    """In-memory implementation of Recovery case repository."""

    def __init__(self):
        self.cases: Dict[UUID, RecoveryCase] = {}
        self.next_id = 1

    def find_by_id(self, id: UUID) -> Optional[RecoveryCase]:
        return self.cases.get(id)

    def find_by_field(self, field: str, value: str) -> List[RecoveryCase]:
        if field == "status":
            return [case for case in self.cases.values() if case.status == value]
        elif field == "buyer_id":
            return [case for case in self.cases.values() if case.buyer_id == UUID(value)]
        elif field == "organization_id":
            return [case for case in self.cases.values() if case.organization_id == UUID(value)]
        elif field == "idempotency_key":
            return [case for case in self.cases.values() if case.idempotency_key == value]
        return []

    def find_by_ids(self, ids: List[UUID]) -> List[RecoveryCase]:
        return [self.cases[id] for id in ids if id in self.cases]

    def find_all(self) -> List[RecoveryCase]:
        return list(self.cases.values())

    def create(self, case_data: dict) -> RecoveryCase:
        """Create a new recovery case."""
        # Validate required fields
        required_fields = ['organization_id', 'buyer_id', 'total_amount', 'strategy']
        for field in required_fields:
            if field not in case_data:
                raise ValueError(f"Missing required field: {field}")

        case = RecoveryCase(
            id=UUID(int=self.next_id),
            organization_id=UUID(case_data['organization_id']),
            buyer_id=UUID(case_data['buyer_id']),
            total_amount=Decimal(str(case_data['total_amount'])),
            strategy=case_data['strategy'],
            status=case_data.get('status', 'created'),
            current_step=case_data.get('current_step'),
            evidence_links=case_data.get('evidence_links', []),
            communication_history=case_data.get('communication_history', []),
            payment_records=case_data.get('payment_records', []),
            dispute_information=case_data.get('dispute_information'),
            escalation_package=case_data.get('escalation_package'),
            case_notes=case_data.get('case_notes'),
            idempotency_key=case_data.get('idempotency_key'),
        )

        self.cases[case.id] = case
        self.next_id += 1
        return case

    def update(self, case: RecoveryCase) -> RecoveryCase:
        """Update an existing case."""
        if case.id not in self.cases:
            raise ValueError(f"Case {case.id} not found")
        self.cases[case.id] = case
        return case

    def delete(self, id: UUID) -> bool:
        """Delete a case."""
        if id in self.cases:
            del self.cases[id]
            return True
        return False

    def search(self, query: str, filters: Optional[dict] = None) -> List[RecoveryCase]:
        """Search for cases."""
        results = self.find_all()
        if not query:
            return results

        # Simple search implementation
        query_lower = query.lower()
        filtered = []
        for case in results:
            if (query_lower in case.status.lower() or
                query_lower in case.buyer_id.__str__().lower() or
                query_lower in case.strategy.lower()):
                filtered.append(case)
        return filtered


class SupabaseRecoveryCaseRepository(BaseRepository):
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

    def create(self, case_data: dict) -> dict:
        # Implementation would use Supabase client
        pass

    def update(self, case_data: dict) -> dict:
        # Implementation would use Supabase client
        pass

    def delete(self, id: UUID) -> bool:
        # Implementation would use Supabase client
        pass

    def search(self, query: str, filters: Optional[dict] = None) -> List[dict]:
        # Implementation would use Supabase client
        pass