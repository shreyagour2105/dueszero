"""Buyer model for DuesZero application."""

from datetime import date
from typing import Optional
from uuid import UUID


class Buyer:
    def __init__(
        self,
        id: UUID,
        organization_id: UUID,
        name: str,
        email: str,
        phone: Optional[str] = None,
        address: Optional[str] = None,
        business_type: Optional[str] = None,
        registration_number: Optional[str] = None,
        address_verification_status: str = "pending",
        created_at: Optional[date] = None,
        updated_at: Optional[date] = None,
    ):
        self.id = id
        self.organization_id = organization_id
        self.name = name
        self.email = email
        self.phone = phone
        self.address = address
        self.business_type = business_type
        self.registration_number = registration_number
        self.address_verification_status = address_verification_status
        self.created_at = created_at or date.today()
        self.updated_at = updated_at or date.today()

    def __repr__(self) -> str:
        return f"Buyer(id={self.id}, name={self.name})"