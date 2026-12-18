"""Model-directed case review with SQLite checkpoints between LangGraph steps."""
import asyncio
import json
from datetime import datetime, timedelta, timezone
from typing import Literal, TypedDict
from urllib.parse import urlsplit

import httpx
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, ConfigDict

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai"

from app import store
from app.core.config import settings
from app.integrations.provider_request import post
from app.engine.recovery import invoice_view, log_event, org_settings

Action = Literal["investigate", "plan", "remind", "finish"]
TOOLS = {
    "investigate": "Collect buyer verification and public evidence for this case.",
    "plan": "Build or refresh the case recovery plan using the current invoice and evidence.",
    "remind": "Ask policy to record a due reminder for the current case.",
    "finish": "Finish this review when no further action is appropriate.",
}


class Reason(BaseModel):
    model_config = ConfigDict(extra="forbid")
    basis: Literal["need_evidence", "evidence_changed", "balance_changed", "overdue",
                   "policy_hold", "already_reviewed", "insufficient_evidence"]


class State(TypedDict):
    org_id: str
    case_id: str
    run_id: str
    result: dict
    steps: list[dict]
    action: Action
    basis: str
    unavailable: bool


class ModelUnavailable(RuntimeError):
    """A required model could not supervise the case."""


def model_connection() -> tuple[str, str]:
    provider = settings.RECOVERY_MODEL_PROVIDER
    if provider == "auto":
        if settings.RECOVERY_MODEL_BASE_URL and settings.RECOVERY_MODEL_API_KEY:
            provider = "openai-compatible"
        elif settings.GEMINI_API_KEY:
            provider = "gemini"
        elif settings.OPENAI_API_KEY:
            provider = "openai"
    if provider == "gemini":
        return GEMINI_BASE_URL, (settings.GEMINI_API_KEY or "").strip()
    if provider == "openai":
        return (settings.RECOVERY_MODEL_BASE_URL or "https://api.openai.com/v1").strip(), (
            settings.OPENAI_API_KEY or settings.RECOVERY_MODEL_API_KEY or ""
        ).strip()
    return (settings.RECOVERY_MODEL_BASE_URL or "").strip(), (settings.RECOVERY_MODEL_API_KEY or "").strip()


def mode() -> str:
    if settings.RECOVERY_MODEL_PROVIDER == "deterministic":
        return "deterministic"
    base_url, key = model_connection()
    if not settings.LANGGRAPH_MODEL.strip() or not key or not base_url:
        return "deterministic" if settings.RECOVERY_MODEL_PROVIDER == "auto" and not key else "deterministic_fallback"
    return "llm_supervised"

async def choose(facts: dict, available: list[str]) -> tuple[Action, str]:
    base_url, key = model_connection()
    google_endpoint = urlsplit(base_url).hostname == urlsplit(GEMINI_BASE_URL).hostname
    functions = [
        {"type": "function", "function": {"name": name, "description": TOOLS[name],
                                         "parameters": Reason.model_json_schema()}}
        for name in available
    ]
    async with httpx.AsyncClient(timeout=settings.RECOVERY_MODEL_TIMEOUT) as client:
        response = await post(
            client, f"{base_url.rstrip('/')}/chat/completions", budget=min(settings.RECOVERY_MODEL_TIMEOUT, 15),
            headers={"Authorization": f"Bearer {key}"},
            json={
                "model": settings.LANGGRAPH_MODEL,
                "messages": [
                    {"role": "system", "content": (
                        "You supervise one invoice recovery review. Choose exactly one provided tool. "
                        "Use only the supplied facts and outcomes. Reconsider after each result. "
                        "Investigate when evidence is missing, even for a case with an existing plan. "
                        "After investigation, use plan to incorporate new verified evidence before finishing. "
                        "Finish on policy holds. "
                        "There are no funds movement or approval tools."
                    )},
                    {"role": "user", "content": json.dumps(facts)},
                ],
                "tools": functions, "tool_choice": "required",
                **({} if google_endpoint else {"parallel_tool_calls": False}),
            },
        )
        response.raise_for_status()
        calls = response.json()["choices"][0]["message"]["tool_calls"]
    if len(calls) != 1 or calls[0]["type"] != "function":
        raise ValueError("expected one supported tool call")
    function = calls[0]["function"]
    action = function["name"]
    if action not in available:
        raise ValueError("tool not available")
    return action, Reason.model_validate_json(function["arguments"]).basis


def _summary(action: str, result: dict) -> dict:
    if action == "investigate":
        return {provider: (result.get(provider) or {}).get("status")
                for provider in ("crustdata", "olostep")}
    if action == "plan":
        return {"strategy": result.get("strategy")}
    return {"status": result.get("status"), "rule": result.get("rule")}


async def decide(state: State):
    from app.workflows.recovery import _closed, _records

    org, case, invoice = _records(state)
    if _closed(case, invoice) or len(state["steps"]) >= settings.LANGGRAPH_MAX_STEPS:
        return {"action": "finish", "basis": "already_reviewed"}
    used = [step["action"] for step in state["steps"]]
    available = ["finish"]
    if case["status"] not in {"awaiting_approval", "settlement_agreed"}:
        if case["status"] in {"open", "plan_active"} and "investigate" not in used:
            available.append("investigate")
        if "plan" not in used or (used[-2:] == ["plan", "investigate"]):
            available.append("plan")
        if invoice_view(invoice)["days_overdue"] and case.get("plan") and "remind" not in used:
            available.append("remind")
    facts = {
        "invoice_status": invoice["status"],
        "case_status": case["status"],
        "days_overdue": invoice_view(invoice)["days_overdue"],
        "has_plan": bool(case.get("plan")),
        "balance_changed": bool(case.get("plan") and case["plan"]["outstanding"] != str(invoice_view(invoice)["outstanding"])),
        "reminders_authorised": bool(org_settings(org)["reminders_authorised"]),
        "outcomes": state["steps"],
    }
    try:
        action, basis = await choose(facts, available)
    except (httpx.HTTPError, TimeoutError, ValueError, TypeError, KeyError, IndexError) as exc:
        status = f"HTTP {exc.response.status_code}" if isinstance(exc, httpx.HTTPStatusError) else type(exc).__name__
        outcome = "Required model stopped the review." if settings.RECOVERY_MODEL_REQUIRED else "Deterministic fallback selected."
        log_event(org, case["id"], "supervisor", "choose_recovery_action", "error",
                  f"Model tool call failed ({status}). {outcome}", {"failure": status})
        return {"action": "finish", "basis": "insufficient_evidence", "unavailable": True}
    log_event(org, case["id"], "supervisor", "choose_recovery_action", "ok",
              f"Selected {action} based on {basis}", {"action": action, "basis": basis, "model": settings.LANGGRAPH_MODEL})
    return {"action": action, "basis": basis}


def _checkpoint(state: State, outcome: dict) -> dict:
    action = state["action"]
    result = {**state["result"], **outcome}
    key = {"investigate": "investigation", "plan": "plan", "remind": "reminder"}[action]
    steps = [*state["steps"], {"action": action, "basis": state["basis"], "outcome": _summary(action, outcome.get(key) or {})}]
    store.recovery_runs.update(state["run_id"], state["org_id"], {"result": result, "steps": steps})
    return {"result": result, "steps": steps}


def _apply_and_checkpoint(state: State) -> dict:
    from app.workflows.recovery import _plan, _remind

    with store.atomic():
        if state["action"] == "plan":
            replan = bool(state["result"].get("investigation")) and not state["result"].get("plan_after_investigation")
            outcome = _plan(state, force=replan)
            if replan:
                outcome["plan_after_investigation"] = True
        else:
            outcome = _remind(state)
        return _checkpoint(state, outcome)


async def execute(state: State):
    from app.workflows.recovery import _investigate, dispatch_reminder

    if state["action"] == "investigate":
        outcome = await _investigate(state, allow_planned=True)
        return _checkpoint(state, outcome)

    checkpoint = await asyncio.to_thread(_apply_and_checkpoint, state)
    reminder = checkpoint["result"].get("reminder")
    if state["action"] == "remind":
        # Commit the queued reminder before external delivery. Resume cannot dispatch twice.
        checkpoint["result"]["reminder"] = await dispatch_reminder(state["org_id"], state["case_id"], reminder)
        checkpoint["steps"][-1]["outcome"] = _summary("remind", checkpoint["result"]["reminder"])
        store.recovery_runs.update(state["run_id"], state["org_id"], checkpoint)
    return checkpoint


_graph = StateGraph(State)
_graph.add_node("decide", decide)
_graph.add_node("execute", execute)
_graph.add_edge(START, "decide")
_graph.add_conditional_edges("decide", lambda state: "finish" if state["action"] == "finish" else "continue",
                             {"finish": END, "continue": "execute"})
_graph.add_edge("execute", "decide")
workflow = _graph.compile()


async def run(org: str, case_id: str, *, resume: bool = False, job_id: str | None = None) -> dict:
    with store.atomic():
        runs = store.recovery_runs.list(org, case_id=case_id)
        attached = next((row for row in reversed(runs) if job_id and row.get("job_id") == job_id), None)
        if attached and attached["status"] in {"completed", "fallback"}:
            return {**attached["result"], "run_id": attached["id"],
                    "mode": "llm_supervised" if attached["status"] == "completed" else "deterministic_fallback"}
        pending = [row for row in runs if row["status"] == "running" and row.get("job_id") is None]
        if attached:
            pending = [attached]
        if pending:
            run = pending[-1]
            age = datetime.now(timezone.utc) - datetime.fromisoformat(run.get("updated_at", run["created_at"]))
            if not resume and age < timedelta(minutes=3):
                return {"run_id": run["id"], "mode": "llm_supervised", "in_progress": True, **run["result"]}
            store.recovery_runs.update(run["id"], org, {"status": "running", "job_id": job_id})
        else:
            run = store.recovery_runs.insert(org, {"case_id": case_id, "job_id": job_id, "status": "running", "steps": [],
                                                   "result": {"investigation": None, "plan": None, "reminder": None}})
    reminder = run["result"].get("reminder")
    if reminder and reminder.get("status") == "queued":
        from app.workflows.recovery import dispatch_reminder
        run["result"]["reminder"] = await dispatch_reminder(org, case_id, reminder)
        store.recovery_runs.update(run["id"], org, {"result": run["result"]})
    result = await workflow.ainvoke({
        "org_id": org, "case_id": case_id, "run_id": run["id"], "result": run["result"],
        "steps": run["steps"], "action": "finish", "basis": "", "unavailable": False,
    }, config={"recursion_limit": 2 * settings.LANGGRAPH_MAX_STEPS + 4})
    if result["unavailable"] and settings.RECOVERY_MODEL_REQUIRED:
        store.recovery_runs.update(run["id"], org, {"status": "failed"})
        raise ModelUnavailable("Required model tool call failed. See the case activity for the failure category.")
    store.recovery_runs.update(run["id"], org, {"status": "fallback" if result["unavailable"] else "completed"})
    return {**result["result"], "run_id": run["id"], "mode": "deterministic_fallback" if result["unavailable"] else "llm_supervised"}
