"""Request-driven, policy-bound recovery for a real workspace case."""
import asyncio
import logging
from datetime import date, timedelta
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from app import store
from app.core.config import settings
from app.engine.recovery import (
    CommunicationAgent,
    Denied,
    Invalid,
    InvestigationAgent,
    PlanningAgent,
    balance,
    invoice_view,
    notify_n8n,
)


class RecoveryState(TypedDict):
    org_id: str
    case_id: str
    investigation: dict[str, Any] | None
    plan: dict[str, Any] | None
    reminder: dict[str, Any] | None


def _records(state: RecoveryState):
    org = state["org_id"]
    case = store.cases.get(state["case_id"], org)
    return org, case, store.invoices.get(case["invoice_id"], org)


def _closed(case, invoice):
    return case["status"] == "closed" or invoice["status"] == "cancelled" or balance(invoice) <= 0


async def _investigate(state: RecoveryState, *, allow_planned: bool = False):
    org, case, invoice = _records(state)
    if not _closed(case, invoice) and (case["status"] == "open" or (allow_planned and case["status"] == "plan_active")):
        return {"investigation": await InvestigationAgent.investigate(org, case)}
    return {"investigation": None}


def _plan(state: RecoveryState, *, force: bool = False):
    with store.atomic():
        org, case, invoice = _records(state)
        if _closed(case, invoice) or case["status"] in {"awaiting_approval", "settlement_agreed"}:
            return {"plan": None}
        plan = case.get("plan")
        if force or not plan or plan["outstanding"] != invoice_view(invoice)["outstanding"]:
            plan = PlanningAgent.build_plan(org, case, "autonomous case review")
        return {"plan": plan}


def _follow_up_due(org, case, reminders):
    plan = case.get("plan") or {}
    if len(reminders) != 1 or plan.get("strategy") != "gentle_follow_up":
        return False
    first_reminder = reminders[0]["created_at"]
    if date.today() < date.fromisoformat(first_reminder[:10]) + timedelta(days=7):
        return False
    return not any(message["created_at"] >= first_reminder
                   for message in store.messages.list(org, case_id=case["id"], direction="inbound"))


def _remind(state: RecoveryState):
    with store.atomic():
        org, case, invoice = _records(state)
        if _closed(case, invoice) or case["status"] in {"awaiting_approval", "settlement_agreed"}:
            return {"reminder": {"status": "case_on_hold"}}
        days = invoice_view(invoice)["days_overdue"]
        if not days:
            return {"reminder": {"status": "not_overdue"}}
        reminders = store.messages.list(org, case_id=case["id"], direction="outbound", kind="reminder")
        pending = next((m for m in reminders if m.get("delivery_status") in {"queued", "sending"}), None)
        if pending:
            return {"reminder": {"status": "queued", "message_id": pending["id"]}}
        if reminders and not _follow_up_due(org, case, reminders):
            return {"reminder": {"status": "already_sent"}}
        try:
            message = CommunicationAgent.send_reminder(org, case, "firm" if days > 45 else "courteous")
        except Denied as error:
            return {"reminder": {"status": "blocked", "rule": error.decision.rule}}
        except Invalid as error:
            return {"reminder": {"status": "blocked", "rule": str(error)}}
        return {"reminder": {"status": message.get("delivery_status", "simulated"), "message_id": message["id"]}}


async def dispatch_reminder(org, case_id, reminder):
    from app.integrations import email
    if not reminder or not reminder.get("message_id"):
        return reminder
    if reminder["status"] == "simulated":
        await notify_n8n(org, case_id, "reminder.sent", {"case_id": case_id, "simulated": True})
    elif reminder["status"] == "queued":
        msg = await asyncio.to_thread(store.messages.get, reminder["message_id"], org)
        prior = msg.get("delivery_status")
        msg = await email.deliver(org, msg)
        reminder = {**reminder, "status": msg["delivery_status"], "delivery": msg["delivery"]}
        if reminder["status"] == "accepted" and prior == "queued":
            await notify_n8n(org, case_id, "reminder.sent", {"case_id": case_id, "simulated": False})
    return reminder


_graph = StateGraph(RecoveryState)
_graph.add_node("investigate", _investigate)
_graph.add_node("create_plan", _plan)
_graph.add_node("remind", _remind)
_graph.add_edge(START, "investigate")
_graph.add_edge("investigate", "create_plan")
_graph.add_edge("create_plan", "remind")
_graph.add_edge("remind", END)
workflow = _graph.compile()


async def run(org: str, case_id: str, *, resume: bool = False, job_id: str | None = None) -> dict[str, Any]:
    from app.workflows import supervisor

    mode = supervisor.mode()
    if settings.RECOVERY_MODEL_REQUIRED and mode != "llm_supervised":
        raise supervisor.ModelUnavailable("Required model is not configured. Check provider, model, endpoint and API key.")
    model_result = {}
    if mode == "llm_supervised":
        model_result = await supervisor.run(org, case_id, resume=resume, job_id=job_id)
        mode = model_result["mode"]
        if mode == "llm_supervised":
            return model_result
    result = await workflow.ainvoke({
        "org_id": org, "case_id": case_id,
        "investigation": None, "plan": None, "reminder": None,
    })
    reminder = result["reminder"]
    result["reminder"] = await dispatch_reminder(org, case_id, reminder)
    return {**model_result, **{key: result[key] or model_result.get(key) for key in
                              ("investigation", "plan", "reminder")}, "mode": mode}


async def review_due_cases(enqueue=None) -> None:
    for workspace in store.settings_t.list(None, autonomous_recovery_enabled=True):
        if not workspace.get("reminders_authorised"):
            continue
        org = workspace["org_id"]
        for case in store.cases.list(org):
            if case.get("demo_mode") or case["status"] in {"closed", "disputed", "awaiting_approval", "settlement_agreed"}:
                continue
            invoice = store.invoices.get(case["invoice_id"], org)
            if not invoice or _closed(case, invoice) or not invoice_view(invoice)["days_overdue"]:
                continue
            reminders = store.messages.list(org, case_id=case["id"], direction="outbound", kind="reminder")
            if reminders and not _follow_up_due(org, case, reminders):
                continue
            try:
                if enqueue is None:
                    await run(org, case["id"])
                else:
                    enqueue(org, "case", case_id=case["id"])
            except Exception:
                logging.getLogger(__name__).exception("Scheduled recovery failed for case %s", case["id"])


async def run_scheduler(interval_seconds: int, enqueue) -> None:
    while True:
        try:
            await review_due_cases(enqueue)
        except Exception:
            logging.getLogger(__name__).exception("Scheduled recovery review failed")
        await asyncio.sleep(interval_seconds)
