"""Agent registry and orchestration system."""

from typing import List, Dict, Any, Optional
from uuid import UUID

from app.models.recovery_case import RecoveryCase
from app.core.container import Container

from app.services.agent import (
    BaseAgent,
    ReconciliationAgent,
    InvestigationAgent,
    PlanningAgent,
    CommunicationAgent,
    NegotiationAgent,
    ComplianceAgent
)


class AgentRegistry:
    """Registry for managing and orchestrating agents."""

    def __init__(self, container: Container):
        self.container = container
        self.agents: Dict[str, BaseAgent] = {}
        self.active_cases: Dict[UUID, RecoveryCase] = {}
        self._initialize_default_agents()

    def _initialize_default_agents(self) -> None:
        """Initialize default agents with agent context."""
        context = self.container.get_agent_context()

        self.register_agent("reconciliation", ReconciliationAgent(context))
        self.register_agent("investigation", InvestigationAgent(context))
        self.register_agent("planning", PlanningAgent(context))
        self.register_agent("communication", CommunicationAgent(context))
        self.register_agent("negotiation", NegotiationAgent(context))
        self.register_agent("compliance", ComplianceAgent(context))

    def register_agent(self, name: str, agent: BaseAgent) -> None:
        """Register an agent by name."""
        self.agents[name] = agent

    def get_agent(self, name: str) -> Optional[BaseAgent]:
        """Get an agent by name."""
        return self.agents.get(name)

    def create_agent_context(self) -> Dict[str, Any]:
        """Create agent execution context from container."""
        return self.container.get_agent_context()

    def get_case(self, case_id: UUID) -> Optional[RecoveryCase]:
        """Get a recovery case by ID."""
        return self.active_cases.get(case_id)

    def create_case(self, case_data: dict) -> RecoveryCase:
        """Create a new recovery case."""
        case_repo = self.container.recovery_case_repository
        case = case_repo.create(case_data)
        self.active_cases[case.id] = case
        return case

    def get_active_cases(self) -> List[RecoveryCase]:
        """Get all active recovery cases."""
        return list(self.active_cases.values())

    def end_case(self, case_id: UUID) -> bool:
        """End a recovery case."""
        if case_id in self.active_cases:
            del self.active_cases[case_id]
            return True
        return False