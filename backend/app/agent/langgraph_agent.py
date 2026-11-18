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
import time
import uuid
import logging
from typing import Dict, Any, List, Optional

from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from backend.app.agent.engine import AgentState, BrowserAction, DecisionEngine, InteractiveElement
from backend.app.agent.mock_adapter import DeterministicMockDecisionAdapter
from backend.app.agent.gemini_decision_adapter import GeminiDecisionAdapter
from backend.app.agent.jev_adapter import JevDecisionAdapter
from backend.app.agent.graph import build_nexus_state_graph, AgentGraphState
from backend.app.core.config import settings

logger = logging.getLogger(__name__)


class NexusAgentOrchestrator:
    """
    Real LangGraph-orchestrated browser agent coordinating the 7-phase execution protocol:
    Observe -> Plan -> Decide -> Validate -> Approve -> Execute -> Verify
    """

    def __init__(self, engine: Optional[DecisionEngine] = None, checkpointer: Optional[Any] = None):
        if engine:
            self.engine = engine
        elif settings.DECISION_ENGINE == "jev":
            self.engine = JevDecisionAdapter()
        elif settings.AI_PROVIDER == "gemini" and settings.GEMINI_API_KEY:
            # Under pytest, default to DeterministicMockDecisionAdapter for fast, deterministic tests
            if os.getenv("PYTEST_CURRENT_TEST"):
                self.engine = DeterministicMockDecisionAdapter()
            else:
                self.engine = GeminiDecisionAdapter()
        else:
            self.engine = DeterministicMockDecisionAdapter()

        self.checkpointer = checkpointer if checkpointer is not None else MemorySaver()
        self.graph = build_nexus_state_graph(self.engine, self.checkpointer)
        self.active_sessions: Dict[str, AgentState] = {}

    def create_session(self, goal: str, url: str, title: Optional[str] = None) -> Dict[str, Any]:
        """Initializes a new stateful agent session with unique thread ID."""
        session_id = f"sess-{uuid.uuid4().hex[:12]}"
        state = AgentState(
            sessionId=session_id,
            goal=goal,
            url=url,
            title=title or "Untitled Page",
            status="INITIALIZED",
        )
        self.active_sessions[session_id] = state
        return {
            "sessionId": session_id,
            "goal": goal,
            "url": url,
            "title": title or "Untitled Page",
            "status": "INITIALIZED",
            "createdAt": time.time(),
        }

    def run_step(self, raw_state: Dict[str, Any]) -> Dict[str, Any]:
        """
        Executes one step through the LangGraph StateGraph.
        Returns execution result or APPROVAL_REQUIRED gate.
        """
        start_time = time.time()
        session_id = raw_state.get("sessionId") or raw_state.get("session_id")
        if not session_id:
            session_id = f"sess-{uuid.uuid4().hex[:12]}"

        goal = raw_state.get("goal", "Browse page")
        url = raw_state.get("url", "")
        title = raw_state.get("title", "")
        cleaned_text = raw_state.get("cleanedText", "")
        raw_elements = raw_state.get("elements", [])

        # Ensure session is registered
        session_state = self.active_sessions.get(session_id)
        if not session_state:
            session_state = AgentState(
                sessionId=session_id,
                goal=goal,
                url=url,
                title=title,
                status="RUNNING",
            )
            self.active_sessions[session_id] = session_state
        else:
            session_state.url = url
            session_state.title = title

        # Build LangGraph input state
        graph_input: AgentGraphState = {
            "sessionId": session_id,
            "goal": goal,
            "url": url,
            "title": title,
            "cleanedText": cleaned_text,
            "elements": raw_elements,
            "trace": [],
            "currentStep": session_state.currentStep,
            "maxSteps": session_state.maxSteps,
            "stepHistory": list(session_state.stepHistory),
            "isApproved": False,
        }

        cfg = {"configurable": {"thread_id": session_id}}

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

            session_state.status = "AWAITING_APPROVAL"
            session_state.stepHistory.append({
                "step": session_state.currentStep,
                "actionType": action.get("actionType"),
                "targetNexusId": action.get("targetNexusId"),
                "targetSelector": action.get("targetSelector"),
                "requiresApproval": True,
                "timestamp": time.time(),
            })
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

        # Check if execution was halted by security policy or prompt injection
        if result.get("blocked"):
            session_state.status = result.get("status", "BLOCKED")
            return {
                "success": False,
                "blocked": True,
                "status": result.get("status", "BLOCKED"),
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
        session_state.stepHistory.append({
            "step": session_state.currentStep,
            "actionType": action.get("actionType"),
            "targetNexusId": action.get("targetNexusId"),
            "targetSelector": action.get("targetSelector"),
            "requiresApproval": False,
            "timestamp": time.time(),
        })
        session_state.currentStep += 1

        return {
            "success": True,
            "status": "DISPATCH_AUTHORIZED",
            "sessionId": session_id,
            "action": action,
            "trace": trace,
            "latency_ms": latency_ms,
        }

    def resume_approval(self, session_id: str, action_id: str, approved: bool) -> Dict[str, Any]:
        """
        Resumes a paused LangGraph StateGraph from its durable checkpoint.
        Passes user approval decision via langgraph.types.Command(resume=...).
        """
        cfg = {"configurable": {"thread_id": session_id}}
        session_state = self.active_sessions.get(session_id)

        try:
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
                session_state.status = "APPROVED" if approved else "REJECTED"
            return {
                "sessionId": session_id,
                "actionId": action_id,
                "approved": approved,
                "status": "APPROVED" if approved else "REJECTED",
                "resumed": False,
                "error": str(e),
            }

    def verify_action(self, req: Dict[str, Any]) -> Dict[str, Any]:
        """
        Outcome validation for phase 6 & 7: EXECUTE & VERIFY.
        Evaluates post-action state mutations and updates agent session state.
        """
        action_id = req.get("actionId") or req.get("action_id", "unknown")
        action_type = req.get("actionType") or req.get("action_type", "CLICK")
        success = req.get("success", True)
        dom_changed = req.get("domChanged", False)
        error = req.get("error")
        state_change = req.get("verifiedStateChange") or ("MUTATED" if dom_changed else "STABLE")
        session_id = req.get("sessionId") or req.get("session_id")

        state = self.active_sessions.get(session_id) if session_id else None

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

    def cancel_session(self, session_id: str) -> Dict[str, Any]:
        """Safely cancels an active agent session."""
        if session_id in self.active_sessions:
            self.active_sessions[session_id].status = "CANCELLED"
            return {"sessionId": session_id, "success": True, "status": "CANCELLED"}
        return {"sessionId": session_id, "success": False, "status": "NOT_FOUND"}

    def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        """Returns details and history of an active agent session."""
        state = self.active_sessions.get(session_id)
        if not state:
            return None
        return {
            "sessionId": state.sessionId,
            "goal": state.goal,
            "url": state.url,
            "title": state.title,
            "status": state.status,
            "currentStep": state.currentStep,
            "stepHistory": state.stepHistory,
        }

    def get_checkpoint_state(self, session_id: str) -> Optional[Dict[str, Any]]:
        """Retrieves raw LangGraph checkpoint snapshot for debugging and auditing."""
        cfg = {"configurable": {"thread_id": session_id}}
        snapshot = self.graph.get_state(cfg)
        if snapshot:
            return {
                "values": snapshot.values,
                "next": snapshot.next,
                "tasks": len(snapshot.tasks),
            }
        return None
