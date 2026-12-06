"""Security gateway implementing deterministic capability-based authorization."""

from typing import List, Dict, Any, Optional
from uuid import UUID
from enum import Enum
from dataclasses import dataclass

from app.models.recovery_case import RecoveryCase


class RiskLevel(str, Enum):
    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"
    PROHIBITED = "prohibited"


class PolicyAction(str, Enum):
    READ = "read"
    WRITE = "write"
    DELETE = "delete"
    APPROVE = "approve"
    SEND_COMMUNICATION = "send_communication"
    MODIFY_FINANCIAL = "modify_financial"
    SHARE_CONFIDENTIAL = "share_confidential"
    EXECUTE_SHELL = "execute_shell"
    ACCESS_EXTERNAL_API = "access_external_api"


@dataclass
class ToolDefinition:
    name: str
    risk_level: RiskLevel
    requires_approval: bool
    resource_scope: List[str]
    modifies_external_state: bool
    timeout_seconds: int
    retry_behavior: str = "bounded_backoff"
    allowed_actions: List[PolicyAction] = None


@dataclass
class PolicyDecision:
    allowed: bool
    risk_level: RiskLevel
    requires_approval: bool
    reason: str
    tool_name: str


class SecurityGateway:
    """
    Deterministic security policy engine.

    Enforces capability-based authorization for all agent actions.
    The LLM cannot bypass this layer.
    """

    def __init__(self):
        self.tool_definitions = self._register_tools()
        self.policy_rules = self._load_policy_rules()

    def _register_tools(self) -> Dict[str, ToolDefinition]:
        """Register all tools with their security properties."""
        return {
            "get_invoice": ToolDefinition(
                name="get_invoice",
                risk_level=RiskLevel.LOW,
                requires_approval=False,
                resource_scope=["invoices"],
                modifies_external_state=False,
                timeout_seconds=30,
                retry_behavior="bounded_backoff",
                allowed_actions=[PolicyAction.READ],
            ),
            "list_buyer_invoices": ToolDefinition(
                name="list_buyer_invoices",
                risk_level=RiskLevel.LOW,
                requires_approval=False,
                resource_scope=["invoices", "buyers"],
                modifies_external_state=False,
                timeout_seconds=30,
                retry_behavior="bounded_backoff",
                allowed_actions=[PolicyAction.READ],
            ),
            "retrieve_evidence": ToolDefinition(
                name="retrieve_evidence",
                risk_level=RiskLevel.LOW,
                requires_approval=False,
                resource_scope=["evidence"],
                modifies_external_state=False,
                timeout_seconds=30,
                retry_behavior="bounded_backoff",
                allowed_actions=[PolicyAction.READ],
            ),
            "extract_document_fields": ToolDefinition(
                name="extract_document_fields",
                risk_level=RiskLevel.LOW,
                requires_approval=False,
                resource_scope=["documents"],
                modifies_external_state=False,
                timeout_seconds=60,
                retry_behavior="bounded_backoff",
                allowed_actions=[PolicyAction.READ],
            ),
            "reconcile_payment": ToolDefinition(
                name="reconcile_payment",
                risk_level=RiskLevel.LOW,
                requires_approval=False,
                resource_scope=["invoices", "payments"],
                modifies_external_state=False,
                timeout_seconds=30,
                retry_behavior="bounded_backoff",
                allowed_actions=[PolicyAction.READ],
            ),
            "calculate_outstanding_balance": ToolDefinition(
                name="calculate_outstanding_balance",
                risk_level=RiskLevel.LOW,
                requires_approval=False,
                resource_scope=["invoices", "payments"],
                modifies_external_state=False,
                timeout_seconds=30,
                retry_behavior="bounded_backoff",
                allowed_actions=[PolicyAction.READ],
            ),
            "research_company": ToolDefinition(
                name="research_company",
                risk_level=RiskLevel.MODERATE,
                requires_approval=False,
                resource_scope=["buyers", "external_data"],
                modifies_external_state=False,
                timeout_seconds=30,
                retry_behavior="bounded_backoff",
                allowed_actions=[PolicyAction.ACCESS_EXTERNAL_API],
            ),
            "retrieve_official_guidance": ToolDefinition(
                name="retrieve_official_guidance",
                risk_level=RiskLevel.MODERATE,
                requires_approval=False,
                resource_scope=["external_guidance"],
                modifies_external_state=False,
                timeout_seconds=30,
                retry_behavior="bounded_backoff",
                allowed_actions=[PolicyAction.ACCESS_EXTERNAL_API],
            ),
            "draft_payment_reminder": ToolDefinition(
                name="draft_payment_reminder",
                risk_level=RiskLevel.LOW,
                requires_approval=False,
                resource_scope=["communications"],
                modifies_external_state=False,
                timeout_seconds=30,
                retry_behavior="bounded_backoff",
                allowed_actions=[PolicyAction.READ],
            ),
            "send_authorised_reminder": ToolDefinition(
                name="send_authorised_reminder",
                risk_level=RiskLevel.MODERATE,
                requires_approval=True,
                resource_scope=["communications", "buyers"],
                modifies_external_state=True,
                timeout_seconds=30,
                retry_behavior="bounded_backoff",
                allowed_actions=[PolicyAction.SEND_COMMUNICATION],
            ),
            "schedule_follow_up": ToolDefinition(
                name="schedule_follow_up",
                risk_level=RiskLevel.MODERATE,
                requires_approval=False,
                resource_scope=["communications"],
                modifies_external_state=True,
                timeout_seconds=30,
                retry_behavior="bounded_backoff",
                allowed_actions=[PolicyAction.SEND_COMMUNICATION],
            ),
            "analyse_buyer_response": ToolDefinition(
                name="analyse_buyer_response",
                risk_level=RiskLevel.LOW,
                requires_approval=False,
                resource_scope=["communications"],
                modifies_external_state=False,
                timeout_seconds=30,
                retry_behavior="bounded_backoff",
                allowed_actions=[PolicyAction.READ],
            ),
            "evaluate_payment_plan": ToolDefinition(
                name="evaluate_payment_plan",
                risk_level=RiskLevel.MODERATE,
                requires_approval=False,
                resource_scope=["payments", "plans"],
                modifies_external_state=False,
                timeout_seconds=30,
                retry_behavior="bounded_backoff",
                allowed_actions=[PolicyAction.READ],
            ),
            "create_approval_request": ToolDefinition(
                name="create_approval_request",
                risk_level=RiskLevel.HIGH,
                requires_approval=True,
                resource_scope=["approvals"],
                modifies_external_state=True,
                timeout_seconds=30,
                retry_behavior="bounded_backoff",
                allowed_actions=[PolicyAction.APPROVE],
            ),
            "generate_case_report": ToolDefinition(
                name="generate_case_report",
                risk_level=RiskLevel.LOW,
                requires_approval=False,
                resource_scope=["reports", "cases"],
                modifies_external_state=False,
                timeout_seconds=30,
                retry_behavior="bounded_backoff",
                allowed_actions=[PolicyAction.READ],
            ),
            "prepare_escalation_package": ToolDefinition(
                name="prepare_escalation_package",
                risk_level=RiskLevel.MODERATE,
                requires_approval=False,
                resource_scope=["cases", "evidence"],
                modifies_external_state=False,
                timeout_seconds=30,
                retry_behavior="bounded_backoff",
                allowed_actions=[PolicyAction.READ],
            ),
            "record_audit_event": ToolDefinition(
                name="record_audit_event",
                risk_level=RiskLevel.LOW,
                requires_approval=False,
                resource_scope=["audit_events"],
                modifies_external_state=False,
                timeout_seconds=30,
                retry_behavior="bounded_backoff",
                allowed_actions=[PolicyAction.READ],
            ),
        }

    def _load_policy_rules(self) -> List[Dict]:
        """Load policy rules for authorization."""
        return [
            {
                "name": "workspace_isolation",
                "description": "Users cannot access data from other workspaces",
                "rule_type": "workspace_isolation",
                "applies_to": ["*"],
            },
            {
                "name": "no_prohibited_actions",
                "description": "Prohibited actions are always blocked",
                "rule_type": "block_prohibited",
                "applies_to": ["*"],
            },
            {
                "name": "high_risk_requires_approval",
                "description": "High-risk actions require owner approval",
                "rule_type": "approval_required",
                "applies_to": ["high_risk_actions"],
            },
            {
                "name": "no_secret_exposure",
                "description": "API keys and secrets must never be exposed",
                "rule_type": "secret_redaction",
                "applies_to": ["*"],
            },
        ]

    def evaluate_tool_call(
        self,
        tool_name: str,
        workspace_id: str,
        user_id: str,
        parameters: Dict[str, Any],
        action: PolicyAction = PolicyAction.READ,
    ) -> PolicyDecision:
        """
        Evaluate whether a tool call is allowed based on security policy.

        Returns a PolicyDecision with the result.
        """
        # Check if tool exists
        if tool_name not in self.tool_definitions:
            return PolicyDecision(
                allowed=False,
                risk_level=RiskLevel.PROHIBITED,
                requires_approval=True,
                reason=f"Tool '{tool_name}' is not registered",
                tool_name=tool_name,
            )

        tool = self.tool_definitions[tool_name]

        # Check workspace isolation (every protected resource)
        if not self._check_workspace_isolation(tool, workspace_id, parameters):
            return PolicyDecision(
                allowed=False,
                risk_level=RiskLevel.PROHIBITED,
                requires_approval=True,
                reason=f"Cross-workspace access denied for tool '{tool_name}'",
                tool_name=tool_name,
            )

        # Check if action is prohibited
        if tool.risk_level == RiskLevel.PROHIBITED:
            return PolicyDecision(
                allowed=False,
                risk_level=RiskLevel.PROHIBITED,
                requires_approval=True,
                reason=f"Tool '{tool_name}' is prohibited",
                tool_name=tool_name,
            )

        # Check if action requires approval
        if tool.requires_approval:
            return PolicyDecision(
                allowed=False,
                risk_level=tool.risk_level,
                requires_approval=True,
                reason=f"Tool '{tool_name}' requires owner approval",
                tool_name=tool_name,
            )

        # Check if action is allowed for this tool
        if action not in (tool.allowed_actions or []):
            return PolicyDecision(
                allowed=False,
                risk_level=tool.risk_level,
                requires_approval=False,
                reason=f"Action '{action}' not allowed for tool '{tool_name}'",
                tool_name=tool_name,
            )

        # Low risk actions within workspace scope are allowed
        return PolicyDecision(
            allowed=True,
            risk_level=tool.risk_level,
            requires_approval=tool.requires_approval,
            reason=f"Tool '{tool_name}' is authorized for workspace {workspace_id}",
            tool_name=tool_name,
        )

    def _check_workspace_isolation(
        self,
        tool: ToolDefinition,
        workspace_id: str,
        parameters: Dict[str, Any],
    ) -> bool:
        """Check if tool parameters respect workspace boundaries."""
        # Check for organization_id or workspace_id in parameters
        for key in ["organization_id", "workspace_id", "org_id"]:
            if key in parameters:
                param_value = str(parameters[key])
                if param_value != workspace_id:
                    return False
        return True

    def check_approval_required(
        self,
        tool_name: str,
        workspace_id: str,
        user_id: str,
        parameters: Dict[str, Any],
    ) -> bool:
        """Check if an action requires owner approval."""
        decision = self.evaluate_tool_call(tool_name, workspace_id, user_id, parameters)
        return decision.requires_approval

    def is_action_prohibited(
        self,
        tool_name: str,
        workspace_id: str,
        user_id: str,
        parameters: Dict[str, Any],
    ) -> bool:
        """Check if an action is prohibited."""
        decision = self.evaluate_tool_call(tool_name, workspace_id, user_id, parameters)
        return not decision.allowed

    def get_tool_definition(self, tool_name: str) -> Optional[ToolDefinition]:
        """Get tool definition by name."""
        return self.tool_definitions.get(tool_name)

    def list_all_tools(self) -> List[ToolDefinition]:
        """List all registered tools."""
        return list(self.tool_definitions.values())


# Global security gateway instance
security_gateway = SecurityGateway()