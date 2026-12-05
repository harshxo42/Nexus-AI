"""
Nexus AI — LangGraph Agent Orchestrator.

Genuine LangGraph orchestration engine coordinating the multi-step browser agent:
Observe -> Plan -> Decide -> Validate -> Approve -> Execute -> Verify

Key Capabilities:
- Genuine LangGraph StateGraph execution with typed nodes and conditional edges
- Durable checkpointing via LangGraph MemorySaver
- Human-in-the-loop interruption via langgraph.types.interrupt
- Resumption with langgraph.types.Command(resume=...)
- Policy enforcement (Zero-RCE, disallowed URI schemes, PII sanitization, prompt injection defense)
- Idempotency-aware outcome verification and safe recovery
"""
import os
import re
import threading
import time
import uuid
import logging
from typing import Dict, Any, List, Optional, Tuple

from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from backend.app.agent.engine import AgentState, BrowserAction, DecisionEngine, InteractiveElement
from backend.app.agent.engine_factory import get_decision_engine
from backend.app.agent.graph import (
    build_nexus_state_graph,
    AgentGraphState,
    VERIFIED_SUCCESS_OUTCOMES,
    _normalize_label,
    _sanitize_url_for_history,
    _resolve_target_metadata,
    _resolve_target_selector,
    _extract_scroll_direction,
)
from backend.app.agent.checkpoint_factory import get_durable_checkpointer
from backend.app.core.config import settings

logger = logging.getLogger(__name__)

TERMINAL_NON_EXECUTABLE_STATUSES = frozenset({
    "CANCELLED",
    "TASK_FAILED",
    "BLOCKED",
    "DUPLICATE_ACTION_BLOCKED",
})

_SINGLE_ACTION_MARKER_RE = re.compile(
    r"\b(exactly\s+once|only\s+once|one\s+time|single\s+action|then\s+stop|and\s+stop|once\s+and\s+stop)\b"
    r"|\b(click|scroll|press|tap)\b[^.;\n]*\bonce\b",
    re.IGNORECASE,
)
_CONDITIONAL_GOAL_RE = re.compile(
    r"\b(if|when|unless|until|whenever|after\s+loading|before)\b|\bonce\s+(?:the|it|you|logged|loaded|ready)\b",
    re.IGNORECASE,
)
_NEGATED_GOAL_RE = re.compile(
    r"\b(do\s+not|don't|never|without|not\s+only|except|avoid)\b",
    re.IGNORECASE,
)
_MULTI_STEP_CONNECTOR_RE = re.compile(
    r"\b(and\s+then|after\s+that|followed\s+by|next,|also|both|twice|multiple|all\s+of|every|each)\b"
    r"|\bthen\s+(?!stop\b)[a-z]+"
    r"|\band\s+(?:click|scroll|type|enter|fill|select|open|navigate|press|submit)\b",
    re.IGNORECASE,
)
_NAV_GOAL_RE = re.compile(
    r"\b(tab|link|navigate|open|page|url|route)\b",
    re.IGNORECASE,
)
_GENERIC_TARGET_NAMES = frozenset({
    "", "it", "this", "that", "something", "anything", "one",
    "button", "tab", "link", "control", "element", "item", "menu", "icon",
    "a button", "the button", "the tab", "a tab", "the link", "a link",
})
_SCROLL_CONTAINER_SCOPE_RE = re.compile(
    r"\b(container|panel|modal|sidebar|list|table|editor|box|section)\b",
    re.IGNORECASE,
)


def _infer_requested_action_type(goal: str) -> Optional[str]:
    lowered = (goal or "").lower()
    has_click = bool(re.search(r"\b(click|press|tap)\b", lowered))
    has_scroll = bool(re.search(r"\bscroll\b", lowered))
    has_type = bool(re.search(r"\b(type|enter|fill|input)\b", lowered))
    has_select = bool(re.search(r"\b(select|choose)\b", lowered))
    has_nav = bool(re.search(r"\b(navigate|go\s+to)\b", lowered))
    matched_types = [
        name for flag, name in (
            (has_click, "CLICK"),
            (has_scroll, "SCROLL"),
            (has_type, "TYPE"),
            (has_select, "SELECT"),
            (has_nav, "NAVIGATE"),
        ) if flag
    ]
    if len(matched_types) == 1:
        return matched_types[0]
    return None


def _extract_click_target_from_goal(goal: str) -> str:
    if not goal:
        return ""
    quoted = re.findall(r"[\"']([^\"']+)[\"']", goal)
    if len(quoted) == 1:
        candidate = _normalize_label(quoted[0])
        return "" if candidate in _GENERIC_TARGET_NAMES else candidate
    match = re.search(
        r"\b(?:click|press|tap)(?:\s+on)?\s+(?:the\s+)?(.+?)"
        r"(?:\s+(?:tab|button|link|control|element|item|menu|icon)\b"
        r"|\s+(?:on|in)\s+the\b"
        r"|\s+(?:exactly\s+once|only\s+once|one\s+time|single\s+action|once\s+and\s+stop|then\s+stop|and\s+stop|once)\b"
        r"|[,.;]|$)",
        goal,
        re.IGNORECASE,
    )
    if not match:
        return ""
    candidate = _normalize_label(match.group(1))
    if candidate in _GENERIC_TARGET_NAMES:
        return ""
    return candidate


def _extract_scroll_direction_from_goal(goal: str) -> str:
    dirs = re.findall(r"\b(down|up|top|bottom|left|right)\b", (goal or "").lower())
    unique_dirs = set(dirs)
    if len(unique_dirs) != 1:
        return ""
    return next(iter(unique_dirs))


def _is_explicit_single_action_goal(goal: str) -> bool:
    if not goal or not goal.strip():
        return False
    if _CONDITIONAL_GOAL_RE.search(goal):
        return False
    if _NEGATED_GOAL_RE.search(goal):
        return False
    if _MULTI_STEP_CONNECTOR_RE.search(goal):
        return False
    if not _SINGLE_ACTION_MARKER_RE.search(goal):
        return False
    return _infer_requested_action_type(goal) in ("CLICK", "SCROLL")


def _find_satisfying_verified_action(
    goal: str,
    step_history: List[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    if not _is_explicit_single_action_goal(goal) or not step_history:
        return None
    expected_type = _infer_requested_action_type(goal)
    if expected_type == "CLICK":
        requested_target = _extract_click_target_from_goal(goal)
        if not requested_target:
            return None
        requires_nav_evidence = bool(_NAV_GOAL_RE.search(goal))
        allowed_outcomes = (
            {"URL_CHANGED", "TAB_SELECTED", "TAB_PANEL_ACTIVATED"}
            if requires_nav_evidence
            else {"URL_CHANGED", "TAB_SELECTED", "TAB_PANEL_ACTIVATED", "DOM_MUTATED"}
        )
        for entry in reversed(step_history):
            if entry.get("actionType") != "CLICK":
                continue
            if entry.get("result") not in allowed_outcomes:
                continue
            if _normalize_label(entry.get("targetLabel")) != requested_target:
                continue
            return entry
        return None

    if expected_type == "SCROLL":
        requested_dir = _extract_scroll_direction_from_goal(goal)
        if not requested_dir:
            return None
        wants_container = bool(_SCROLL_CONTAINER_SCOPE_RE.search(goal))
        wants_page = bool(re.search(r"\bpage\b", goal, re.IGNORECASE)) and not wants_container
        for entry in reversed(step_history):
            if entry.get("actionType") != "SCROLL":
                continue
            if entry.get("result") != "SCROLL_POSITION_CHANGED":
                continue
            if (entry.get("scrollDirection") or "").lower() != requested_dir:
                continue
            has_target = bool(entry.get("targetNexusId"))
            if wants_container and not has_target:
                continue
            if wants_page and has_target:
                continue
            return entry
        return None

    return None


class NexusAgentOrchestrator:
    """
    Real LangGraph-orchestrated browser agent coordinating the 7-phase execution protocol:
    Observe -> Plan -> Decide -> Validate -> Approve -> Execute -> Verify
    Features:
    - User-bound thread isolation ({user_id}:{session_id})
    - Durable checkpointing backed by PostgreSQL / SqliteSaver
    - HITL interruption & resumption via Command(resume=...)
    """

    def __init__(self, engine: Optional[DecisionEngine] = None, checkpointer: Optional[Any] = None):
        self.engine = engine if engine is not None else get_decision_engine()
        self.checkpointer = checkpointer if checkpointer is not None else get_durable_checkpointer()
        self.graph = build_nexus_state_graph(self.engine, self.checkpointer)
        self.active_sessions: Dict[str, AgentState] = {}
        self.user_engines: Dict[str, str] = {}
        self._engine_lock = threading.Lock()

    def set_engine(self, engine: DecisionEngine) -> None:
        """
        Replaces the orchestrator's default fallback DecisionEngine.
        Note: Per-user selections should use set_user_engine() to avoid mutating shared state.
        """
        self.engine = engine
        self.graph = build_nexus_state_graph(self.engine, self.checkpointer)

    def set_user_engine(self, user_id: str, engine_name: str) -> DecisionEngine:
        """Sets the preferred DecisionEngine for a specific user without mutating global/other-user state."""
        validated = get_decision_engine(requested_engine=engine_name)
        canonical_name = getattr(validated, "provider_name", engine_name)
        with self._engine_lock:
            self.user_engines[user_id] = canonical_name
        return validated

    def get_user_engine(self, user_id: Optional[str]) -> DecisionEngine:
        """Returns the DecisionEngine scoped to user_id, or the orchestrator default."""
        if user_id and user_id not in ("anonymous", "legacy"):
            with self._engine_lock:
                selected = self.user_engines.get(user_id)
            if selected:
                return get_decision_engine(requested_engine=selected)
        return self.engine

    def _complete_early(
        self,
        session_state: AgentState,
        cfg: Dict[str, Any],
        reasoning: str,
        trace: List[Dict[str, Any]],
        latency_ms: int,
    ) -> Dict[str, Any]:
        """Marks session TASK_COMPLETED deterministically and persists checkpoint state."""
        try:
            snap = self.graph.get_state(cfg)
            if not snap or not snap.values:
                raise RuntimeError("Missing durable checkpoint snapshot for session completion.")
            self.graph.update_state(cfg, {"status": "TASK_COMPLETED", "success": True})
        except Exception as exc:
            logger.error("Failed to persist durable TASK_COMPLETED state: %s", exc)
            session_state.status = "TASK_FAILED"
            return {
                "success": False,
                "status": "TASK_FAILED",
                "blocked": True,
                "error": f"Durable completion persistence failed: {exc}",
                "reasoning": f"Failed to persist durable completion state: {exc}",
                "trace": trace,
                "latency_ms": latency_ms,
            }

        session_state.status = "TASK_COMPLETED"
        return {
            "success": True,
            "status": "TASK_COMPLETED",
            "action": {
                "actionId": f"act-complete-{uuid.uuid4().hex[:8]}",
                "actionType": "COMPLETE",
                "reasoning": reasoning,
                "requiresApproval": False,
            },
            "reasoning": reasoning,
            "trace": trace,
            "latency_ms": latency_ms,
        }

    def close(self) -> None:
        """Closes underlying checkpointer connection if supported."""
        if hasattr(self, "checkpointer") and self.checkpointer is not None:
            if hasattr(self.checkpointer, "close") and callable(self.checkpointer.close):
                try:
                    self.checkpointer.close()
                except Exception:
                    pass
            elif hasattr(self.checkpointer, "conn") and hasattr(self.checkpointer.conn, "close"):
                try:
                    self.checkpointer.conn.close()
                except Exception:
                    pass

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

    def _get_thread_id(self, session_id: str, user_id: Optional[str] = None) -> str:
        """Constructs user-bound thread identifier to prevent cross-user checkpoint access."""
        if user_id and user_id not in ("anonymous", "legacy"):
            return f"{user_id}:{session_id}"
        return session_id

    def create_session(
        self,
        goal: str,
        url: str,
        title: Optional[str] = None,
        user_id: str = "anonymous",
        decision_engine: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Initializes a new stateful agent session with user-bound thread ID and pinned engine."""
        session_id = f"sess-{uuid.uuid4().hex[:12]}"
        with self._engine_lock:
            pinned_engine = decision_engine or self.user_engines.get(user_id)
        state = AgentState(
            sessionId=session_id,
            userId=user_id,
            goal=goal,
            url=url,
            title=title or "Untitled Page",
            status="INITIALIZED",
            decisionEngine=pinned_engine,
        )
        self.active_sessions[session_id] = state
        return {
            "sessionId": session_id,
            "userId": user_id,
            "goal": goal,
            "url": url,
            "title": title or "Untitled Page",
            "status": "INITIALIZED",
            "decisionEngine": pinned_engine or getattr(self.engine, "provider_name", "mock"),
            "createdAt": time.time(),
        }

    def run_step(self, raw_state: Dict[str, Any], user_id: str = "anonymous") -> Dict[str, Any]:
        """
        Executes one step through the LangGraph StateGraph.
        Returns execution result or APPROVAL_REQUIRED gate.
        Enforces user ownership against cross-user tampering.
        """
        start_time = time.time()
        session_id = raw_state.get("sessionId") or raw_state.get("session_id")
        if not session_id:
            session_id = f"sess-{uuid.uuid4().hex[:12]}"

        # Validate multi-user ownership
        session_state = self.active_sessions.get(session_id)
        if session_state and session_state.userId and session_state.userId not in ("anonymous", "legacy"):
            if user_id != "anonymous" and session_state.userId != user_id:
                raise PermissionError(f"Access denied: Session '{session_id}' belongs to user '{session_state.userId}'")

        goal = raw_state.get("goal", "Browse page")
        url = raw_state.get("url", "")
        title = raw_state.get("title", "")
        cleaned_text = raw_state.get("cleanedText", "")
        raw_elements = raw_state.get("elements", [])

        # Ensure session is registered; recover from durable checkpoint if not in memory
        thread_id_lookup = self._get_thread_id(session_id, user_id)
        if not session_state:
            snapshot = self.graph.get_state({"configurable": {"thread_id": thread_id_lookup}})
            if snapshot and snapshot.values:
                vals = snapshot.values
                owner_id = vals.get("userId", user_id)
                if user_id != "anonymous" and owner_id and owner_id not in ("anonymous", "legacy") and owner_id != user_id:
                    raise PermissionError(f"Access denied: Session '{session_id}' belongs to user '{owner_id}'")
                session_state = AgentState(
                    sessionId=session_id,
                    userId=owner_id,
                    goal=vals.get("goal", goal),
                    url=url or vals.get("url", ""),
                    title=title or vals.get("title", ""),
                    status=vals.get("status", "RUNNING"),
                    currentStep=vals.get("currentStep", 1),
                    stepHistory=vals.get("stepHistory", []),
                    decisionEngine=vals.get("decisionEngine"),
                )
            else:
                with self._engine_lock:
                    pinned_engine = self.user_engines.get(user_id)
                session_state = AgentState(
                    sessionId=session_id,
                    userId=user_id,
                    goal=goal,
                    url=url,
                    title=title,
                    status="RUNNING",
                    decisionEngine=pinned_engine,
                )
            self.active_sessions[session_id] = session_state
        else:
            session_state.url = url
            session_state.title = title
            if user_id != "anonymous" and session_state.userId == "anonymous":
                session_state.userId = user_id

        thread_id = self._get_thread_id(session_id, session_state.userId)
        cfg = {"configurable": {"thread_id": thread_id}}

        if session_state.status == "TASK_COMPLETED":
            return {
                "success": True,
                "status": "TASK_COMPLETED",
                "action": {
                    "actionId": f"act-complete-{uuid.uuid4().hex[:8]}",
                    "actionType": "COMPLETE",
                    "reasoning": "Session already completed.",
                    "requiresApproval": False,
                },
                "reasoning": "Session already completed.",
                "trace": [],
                "latency_ms": int((time.time() - start_time) * 1000),
            }

        if session_state.status in TERMINAL_NON_EXECUTABLE_STATUSES:
            return {
                "success": False,
                "blocked": True,
                "status": session_state.status,
                "reason": f"Session is in terminal state '{session_state.status}' and cannot dispatch new actions.",
                "trace": [],
                "latency_ms": int((time.time() - start_time) * 1000),
            }

        authoritative_goal = (session_state.goal or "").strip() or goal
        incoming_goal = (raw_state.get("goal") or "").strip()
        if (
            (session_state.currentStep > 1 or len(session_state.stepHistory) > 0)
            and session_state.goal
            and incoming_goal
            and _normalize_label(incoming_goal) != _normalize_label(session_state.goal)
        ):
            return {
                "success": False,
                "blocked": True,
                "status": "BLOCKED",
                "reason": "Goal mismatch: session goal cannot be changed after initialization.",
                "trace": [],
                "latency_ms": int((time.time() - start_time) * 1000),
            }

        satisfied_entry = _find_satisfying_verified_action(authoritative_goal, session_state.stepHistory)
        if satisfied_entry is not None:
            return self._complete_early(
                session_state,
                cfg,
                reasoning=(
                    f"Single-action goal already satisfied by verified "
                    f"{satisfied_entry.get('actionType')} ({satisfied_entry.get('result')}) "
                    f"on '{satisfied_entry.get('targetLabel') or satisfied_entry.get('targetNexusId')}'."
                ),
                trace=[],
                latency_ms=int((time.time() - start_time) * 1000),
            )

        # Build LangGraph input state (preserve pinned decisionEngine across steps)
        graph_input: AgentGraphState = {
            "sessionId": session_id,
            "userId": session_state.userId,
            "goal": authoritative_goal,
            "url": url,
            "title": title,
            "cleanedText": cleaned_text,
            "elements": raw_elements,
            "trace": [],
            "currentStep": session_state.currentStep,
            "maxSteps": session_state.maxSteps,
            "stepHistory": list(session_state.stepHistory),
            "isApproved": False,
            "decisionEngine": session_state.decisionEngine,
        }

        # Invoke LangGraph StateGraph
        result = self.graph.invoke(graph_input, config=cfg)
        latency_ms = int((time.time() - start_time) * 1000)

        trace = result.get("trace", [])

        # Check if LangGraph triggered an interrupt (Human-In-The-Loop gate)
        interrupts = result.get("__interrupt__", [])
        if interrupts:
            interrupt_val = interrupts[0].value if hasattr(interrupts[0], "value") else interrupts[0]
            action = interrupt_val.get("action", {}) if isinstance(interrupt_val, dict) else {}
            reason = interrupt_val.get("reason", "Awaiting human approval") if isinstance(interrupt_val, dict) else ""

            target_label, target_tag, target_role = _resolve_target_metadata(raw_elements, action)
            session_state.status = "AWAITING_APPROVAL"
            history_entry: Dict[str, Any] = {
                "step": session_state.currentStep,
                "actionId": action.get("actionId"),
                "actionType": action.get("actionType"),
                "result": "PENDING_VERIFICATION",
                "targetNexusId": action.get("targetNexusId"),
                "targetSelector": _resolve_target_selector(raw_elements, action),
                "targetLabel": target_label,
                "targetTag": target_tag,
                "targetRole": target_role,
                "sourceUrl": _sanitize_url_for_history(url),
                "requiresApproval": True,
                "timestamp": time.time(),
            }
            scroll_dir = _extract_scroll_direction(action)
            if scroll_dir:
                history_entry["scrollDirection"] = scroll_dir
            session_state.stepHistory.append(history_entry)
            session_state.currentStep += 1

            return {
                "success": True,
                "status": "APPROVAL_REQUIRED",
                "sessionId": session_id,
                "action": action,
                "reasoning": action.get("reasoning", reason),
                "trace": trace,
                "latency_ms": latency_ms,
            }

        # Check if execution was halted by security policy, prompt injection, or duplicate guard
        if result.get("blocked"):
            blocked_status = result.get("status", "BLOCKED")
            session_state.status = blocked_status
            if blocked_status == "DUPLICATE_ACTION_BLOCKED":
                self.graph.update_state(
                    cfg,
                    {"status": "DUPLICATE_ACTION_BLOCKED", "blocked": True, "success": False},
                )
            return {
                "success": False,
                "blocked": True,
                "status": blocked_status,
                "reason": result.get("reason", "Action blocked by security policy."),
                "trace": trace,
                "latency_ms": latency_ms,
            }

        status = result.get("status", "DISPATCH_AUTHORIZED")
        session_state.status = status
        action = result.get("action", {})

        if status == "TASK_COMPLETED":
            return {
                "success": True,
                "status": "TASK_COMPLETED",
                "action": action,
                "reasoning": action.get("reasoning", "Goal accomplished"),
                "trace": trace,
                "latency_ms": latency_ms,
            }

        if status == "TASK_FAILED":
            return {
                "success": False,
                "status": "TASK_FAILED",
                "action": action,
                "reasoning": action.get("reasoning", "Goal impossible or failed"),
                "trace": trace,
                "latency_ms": latency_ms,
            }

        # Non-consequential action auto-authorized
        target_label, target_tag, target_role = _resolve_target_metadata(raw_elements, action)
        history_entry = {
            "step": session_state.currentStep,
            "actionId": action.get("actionId"),
            "actionType": action.get("actionType"),
            "result": "PENDING_VERIFICATION",
            "targetNexusId": action.get("targetNexusId"),
            "targetSelector": action.get("targetSelector"),
            "targetLabel": target_label,
            "targetTag": target_tag,
            "targetRole": target_role,
            "sourceUrl": _sanitize_url_for_history(url),
            "requiresApproval": False,
            "timestamp": time.time(),
        }
        scroll_dir = _extract_scroll_direction(action)
        if scroll_dir:
            history_entry["scrollDirection"] = scroll_dir
        session_state.stepHistory.append(history_entry)
        session_state.currentStep += 1

        return {
            "success": True,
            "status": "DISPATCH_AUTHORIZED",
            "sessionId": session_id,
            "action": action,
            "trace": trace,
            "latency_ms": latency_ms,
        }

    def resume_approval(self, session_id: str, action_id: str, approved: bool, user_id: str = "anonymous") -> Dict[str, Any]:
        """
        Resumes a paused LangGraph StateGraph from its durable checkpoint.
        Passes user approval decision via langgraph.types.Command(resume=...).
        Enforces user ownership against cross-user tampering.
        """
        session_state = self.active_sessions.get(session_id)
        effective_user_id = session_state.userId if session_state and session_state.userId else user_id
        thread_id = self._get_thread_id(session_id, effective_user_id)
        cfg = {"configurable": {"thread_id": thread_id}}

        # If session not in memory (e.g. after process restart), restore from durable checkpoint
        if not session_state:
            snapshot = self.graph.get_state(cfg)
            if snapshot and snapshot.values:
                vals = snapshot.values
                owner_id = vals.get("userId", user_id)
                if user_id != "anonymous" and owner_id and owner_id not in ("anonymous", "legacy") and owner_id != user_id:
                    return {
                        "sessionId": session_id,
                        "actionId": action_id,
                        "approved": False,
                        "status": "FORBIDDEN",
                        "resumed": False,
                        "error": f"Access denied: Session '{session_id}' belongs to user '{owner_id}'",
                    }
                session_state = AgentState(
                    sessionId=session_id,
                    userId=owner_id,
                    goal=vals.get("goal", ""),
                    url=vals.get("url", ""),
                    title=vals.get("title", ""),
                    status=vals.get("status", "WAITING_APPROVAL"),
                    currentStep=vals.get("currentStep", 1),
                    stepHistory=vals.get("stepHistory", []),
                    decisionEngine=vals.get("decisionEngine"),
                )
                self.active_sessions[session_id] = session_state

        if session_state and session_state.userId and session_state.userId not in ("anonymous", "legacy"):
            if user_id != "anonymous" and session_state.userId != user_id:
                return {
                    "sessionId": session_id,
                    "actionId": action_id,
                    "approved": False,
                    "status": "FORBIDDEN",
                    "resumed": False,
                    "error": f"Access denied: Session '{session_id}' belongs to user '{session_state.userId}'",
                }

        if session_state and session_state.status in ("TASK_COMPLETED", *TERMINAL_NON_EXECUTABLE_STATUSES):
            return {
                "sessionId": session_id,
                "actionId": action_id,
                "approved": False,
                "status": session_state.status,
                "resumed": False,
                "error": f"Cannot resume session in terminal state '{session_state.status}'.",
            }

        if not session_state:
            return {
                "sessionId": session_id,
                "actionId": action_id,
                "approved": False,
                "status": "SESSION_NOT_FOUND",
                "resumed": False,
                "error": "No valid agent session exists.",
            }

        try:
            snapshot = self.graph.get_state(cfg)
            values = snapshot.values or {}
            pending_action = values.get("action") or {}

            pending_interrupt = any(
                isinstance(item.value, dict)
                and (item.value.get("action") or {}).get("actionId") == action_id
                for task in snapshot.tasks
                for item in task.interrupts
            )

            if (
                session_state.status == "CANCELLED"
                or values.get("status") == "CANCELLED"
                or "approve" not in snapshot.next
                or not action_id
                or pending_action.get("actionId") != action_id
                or not pending_interrupt
            ):
                return {
                    "sessionId": session_id,
                    "actionId": action_id,
                    "approved": False,
                    "status": "APPROVAL_NOT_PENDING",
                    "resumed": False,
                    "error": "No matching pending approval exists.",
                }

            resumed = self.graph.invoke(
                Command(resume={"approved": approved, "actionId": action_id}),
                config=cfg,
            )
            new_status = resumed.get("status", "APPROVED" if approved else "REJECTED")
            if session_state:
                session_state.status = new_status

            return {
                "sessionId": session_id,
                "actionId": action_id,
                "approved": approved,
                "status": "APPROVED" if approved else "REJECTED",
                "graphStatus": new_status,
                "resumed": True,
            }
        except Exception as e:
            logger.warning("LangGraph approval resume error: %s", e)
            if session_state:
                session_state.status = "APPROVAL_FAILED"
            return {
                "sessionId": session_id,
                "actionId": action_id,
                "approved": False,
                "status": "APPROVAL_FAILED",
                "resumed": False,
                "error": "Approval could not be resumed safely.",
            }

    def verify_action(self, req: Dict[str, Any], user_id: str = "anonymous") -> Dict[str, Any]:
        """
        Outcome validation for phase 6 & 7: EXECUTE & VERIFY.
        Evaluates post-action state mutations and updates agent session state.
        """
        action_id = req.get("actionId") or req.get("action_id", "unknown")
        action_type = req.get("actionType") or req.get("action_type", "CLICK")
        success = req.get("success") is True
        dom_changed = req.get("domChanged", False)
        error = req.get("error")
        state_change = req.get("verifiedStateChange") or ("MUTATED" if dom_changed else "STABLE")
        session_id = req.get("sessionId") or req.get("session_id")

        state = self.active_sessions.get(session_id) if session_id else None
        if state and state.userId and state.userId not in ("anonymous", "legacy"):
            if user_id != "anonymous" and state.userId != user_id:
                return {
                    "status": "FORBIDDEN",
                    "actionId": action_id,
                    "success": False,
                    "error": f"Access denied: Session belongs to '{state.userId}'",
                    "verified": False,
                }

        def reject_verification(reason):
            return {
                "status": "VERIFICATION_REJECTED",
                "actionId": action_id,
                "success": False,
                "verified": False,
                "error": reason,
            }

        if not session_id or not action_id:
            return reject_verification("Missing session or action identity.")

        effective_user = state.userId if state and state.userId else user_id
        cfg = {
            "configurable": {
                "thread_id": self._get_thread_id(session_id, effective_user)
            }
        }

        try:
            snapshot = self.graph.get_state(cfg)
            values = snapshot.values or {}
            authorized_action = values.get("action") or {}

            if not values:
                return reject_verification("Unknown session.")

            owner = values.get("userId")
            if owner and owner not in ("anonymous", "legacy", user_id) and user_id != "anonymous":
                return {
                    "status": "FORBIDDEN",
                    "actionId": action_id,
                    "success": False,
                    "verified": False,
                    "error": "Session ownership mismatch.",
                }

            if (
                values.get("status") != "DISPATCH_AUTHORIZED"
                or snapshot.next
                or (state and state.status == "CANCELLED")
                or authorized_action.get("actionId") != action_id
                or authorized_action.get("actionType") != action_type
            ):
                return reject_verification("Action is not authorized for verification.")

            history = [
                dict(entry)
                for entry in values.get("stepHistory", [])
            ]

            matching_entry = next(
                (entry for entry in reversed(history)
                 if entry.get("actionId") == action_id),
                None
            )

            if matching_entry is None:
                return reject_verification("Action history is missing.")

            if matching_entry.get("result") != "PENDING_VERIFICATION":
                return reject_verification("Action has already been verified.")

            evidence = {
                "CLICK": {"DOM_MUTATED", "URL_CHANGED", "TAB_SELECTED", "TAB_PANEL_ACTIVATED"},
                "TYPE": {"INPUT_VALUE_CONFIRMED"},
                "SELECT": {"SELECT_VALUE_CONFIRMED"},
                "SCROLL": {"SCROLL_POSITION_CHANGED"},
                "WAIT_FOR_ELEMENT": {"ELEMENT_FOUND"},
                "NAVIGATE": {"URL_CHANGED"},
            }

            if success and state_change not in evidence.get(action_type, set()):
                return reject_verification("Unsupported outcome evidence.")

            matching_entry["result"] = (
                "FAILED" if not success or error else state_change
            )
            matching_entry["postActionUrl"] = _sanitize_url_for_history(
                req.get("postActionUrl") or req.get("post_action_url") or ""
            )

            self.graph.update_state(
                cfg,
                {"stepHistory": history},
            )

            if state:
                state.stepHistory = history

        except Exception as exc:
            logger.warning("Verification checkpoint error: %s", exc)
            return reject_verification("Could not persist verification safely.")

        if not success or error:
            # Idempotent actions can safely retry; non-idempotent cannot
            is_idempotent = action_type in ["SCROLL", "WAIT_FOR_ELEMENT", "EXTRACT"]
            return {
                "status": "VERIFIED_FAILURE",
                "actionId": action_id,
                "success": False,
                "error": error or "Action failed to execute in browser DOM.",
                "postActionState": "ERROR",
                "safeToRetry": is_idempotent,
                "verified": True,
            }

        if state and state.currentStep > state.maxSteps:
            state.status = "MAX_STEPS_REACHED"

        return {
            "status": "VERIFIED",
            "actionId": action_id,
            "actionType": action_type,
            "success": True,
            "postActionState": state_change,
            "verified": True,
        }

    def cancel_session(self, session_id: str, user_id: str = "anonymous") -> Dict[str, Any]:
        """Safely cancels an active agent session with ownership validation and durable state persistence."""
        session_state = self.active_sessions.get(session_id)
        if not session_state:
            # Check if session exists in checkpointer across restarts
            thread_id = self._get_thread_id(session_id, user_id)
            snapshot = self.graph.get_state({"configurable": {"thread_id": thread_id}})
            if snapshot and snapshot.values:
                owner_id = snapshot.values.get("userId", user_id)
                if user_id != "anonymous" and owner_id and owner_id not in ("anonymous", "legacy") and owner_id != user_id:
                    return {"sessionId": session_id, "success": False, "status": "FORBIDDEN"}
                session_state = AgentState(
                    sessionId=session_id,
                    userId=owner_id,
                    goal=snapshot.values.get("goal", ""),
                    url=snapshot.values.get("url", ""),
                    title=snapshot.values.get("title", ""),
                    status=snapshot.values.get("status", "INITIALIZED"),
                )
                self.active_sessions[session_id] = session_state

        if session_state:
            if session_state.userId and session_state.userId not in ("anonymous", "legacy"):
                if user_id != "anonymous" and session_state.userId != user_id:
                    return {"sessionId": session_id, "success": False, "status": "FORBIDDEN"}
            session_state.status = "CANCELLED"

            # Persist CANCELLED status into durable checkpointer (PostgreSQL/SQLite)
            thread_id = self._get_thread_id(session_id, session_state.userId)
            try:
                self.graph.update_state(
                    {"configurable": {"thread_id": thread_id}},
                    {"status": "CANCELLED"},
                )
            except Exception as e:
                logger.warning("Could not persist CANCELLED status to checkpointer: %s", e)

            return {"sessionId": session_id, "success": True, "status": "CANCELLED"}
        return {"sessionId": session_id, "success": False, "status": "NOT_FOUND"}

    def get_session(self, session_id: str, user_id: str = "anonymous") -> Optional[Dict[str, Any]]:
        """Returns details and history of an active agent session with ownership validation."""
        state = self.active_sessions.get(session_id)
        if not state:
            thread_id = self._get_thread_id(session_id, user_id)
            snapshot = self.graph.get_state({"configurable": {"thread_id": thread_id}})
            if snapshot and snapshot.values:
                vals = snapshot.values
                owner_id = vals.get("userId", user_id)
                if user_id != "anonymous" and owner_id and owner_id not in ("anonymous", "legacy") and owner_id != user_id:
                    return None
                state = AgentState(
                    sessionId=session_id,
                    userId=owner_id,
                    goal=vals.get("goal", ""),
                    url=vals.get("url", ""),
                    title=vals.get("title", ""),
                    status=vals.get("status", "INITIALIZED"),
                    currentStep=vals.get("currentStep", 1),
                    stepHistory=vals.get("stepHistory", []),
                    decisionEngine=vals.get("decisionEngine"),
                )
                self.active_sessions[session_id] = state
            else:
                return None

        if state.userId and state.userId not in ("anonymous", "legacy"):
            if user_id != "anonymous" and state.userId != user_id:
                return None  # Prevent IDOR: hide existence or deny cross-user access
        return {
            "sessionId": state.sessionId,
            "userId": state.userId,
            "goal": state.goal,
            "url": state.url,
            "title": state.title,
            "status": state.status,
            "currentStep": state.currentStep,
            "stepHistory": state.stepHistory,
            "decisionEngine": state.decisionEngine,
        }

    def get_checkpoint_state(self, session_id: str, user_id: str = "anonymous") -> Optional[Dict[str, Any]]:
        """Retrieves raw LangGraph checkpoint snapshot for debugging and auditing."""
        session_state = self.active_sessions.get(session_id)
        if session_state and session_state.userId and session_state.userId not in ("anonymous", "legacy"):
            if user_id != "anonymous" and session_state.userId != user_id:
                return None

        effective_user_id = session_state.userId if session_state and session_state.userId else user_id
        thread_id = self._get_thread_id(session_id, effective_user_id)
        cfg = {"configurable": {"thread_id": thread_id}}
        snapshot = self.graph.get_state(cfg)
        if snapshot and snapshot.values:
            owner_id = snapshot.values.get("userId")
            if user_id != "anonymous" and owner_id and owner_id not in ("anonymous", "legacy") and owner_id != user_id:
                return None
            return {
                "values": snapshot.values,
                "next": snapshot.next,
                "tasks": len(snapshot.tasks),
            }
        return None
