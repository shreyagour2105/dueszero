"""Base repository class for data access."""

from abc import ABC, abstractmethod
from typing import List, Dict, Optional, Tuple
from uuid import UUID


class BaseRepository(ABC):
    """Base repository interface."""

    @abstractmethod
    def find_by_id(self, id: UUID) -> object:
        """Find an entity by its ID."""
        pass

    @abstractmethod
    def find_by_field(self, field: str, value: str) -> List[object]:
        """Find entities by a specific field value."""
        pass

    @abstractmethod
    def find_by_ids(self, ids: List[UUID]) -> List[object]:
        """Find entities by a list of IDs."""
        pass

    @abstractmethod
    def find_all(self) -> List[object]:
        """Find all entities."""
        pass

    @abstractmethod
    def create(self, entity: object) -> object:
        """Create a new entity."""
        pass

    @abstractmethod
    def update(self, entity: object) -> object:
        """Update an existing entity."""
        pass

    @abstractmethod
    def delete(self, id: UUID) -> bool:
        """Delete an entity by ID."""
        pass

    @abstractmethod
    def search(self, query: str, filters: Optional[Dict] = None) -> List[object]:
        """Search for entities with a query string."""
        pass