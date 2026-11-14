from typing import Dict, Any, List, Optional
import time
from backend.app.agent.engine import AgentState, BrowserAction, DecisionEngine
from backend.app.agent.mock_adapter import DeterministicMockDecisionAdapter
from backend.app.agent.jev_adapter import JevDecisionAdapter
from backend.app.core.security import sanitize_pii, detect_prompt_injection, validate_browser_action
from backend.app.core.config import settings

class NexusAgentOrchestrator:
    """
    Agentic Workflow Engine enforcing:
    Observe -> Plan -> Decide -> Validate -> Approve -> Execute -> Verify
    """

    def __init__(self, engine: Optional[DecisionEngine] = None):
        if engine:
            self.engine = engine
        elif settings.DECISION_ENGINE == "jev":
            self.engine = JevDecisionAdapter()
        else:
            self.engine = DeterministicMockDecisionAdapter()

    def run_step(self, raw_state: Dict[str, Any]) -> Dict[str, Any]:
        """
        Executes one full cycle of the Observe -> Plan -> Decide -> Validate lifecycle.
        Returns execution result or APPROVAL_REQUIRED gate.
        """
        start_time = time.time()
        trace = []

        # 1. OBSERVE: Sanitize untrusted content & scan for threats
        cleaned_text = raw_state.get("cleanedText", "")
        sanitized_text, pii_redactions = sanitize_pii(cleaned_text)
        has_threat, threat_details = detect_prompt_injection(cleaned_text)

        trace.append({
            "phase": "OBSERVE",
            "status": "COMPLETED",
            "details": {
                "pii_redactions": pii_redactions,
                "threat_detected": has_threat,
                "threat_details": threat_details,
            }
        })

        if has_threat:
            return {
                "success": False,
                "blocked": True,
                "reason": f"Execution halted by security policy: {threat_details}",
                "trace": trace,
            }

        # 2. PLAN & DECIDE: Pass structured state to Decision Engine
        state = AgentState(
            goal=raw_state.get("goal", "Browse page"),
            url=raw_state.get("url", ""),
            title=raw_state.get("title", ""),
            elements=raw_state.get("elements", []),
        )

        trace.append({
            "phase": "PLAN",
            "status": "COMPLETED",
            "details": f"Generated plan for goal: '{state.goal}' across {len(state.elements)} elements.",
        })

        action: BrowserAction = self.engine.decide_next_action(state)

        trace.append({
            "phase": "DECIDE",
            "status": "COMPLETED",
            "action": action.model_dump(),
        })

        # 3. VALIDATE: Validate against security policy & whitelist
        is_valid, validation_error = validate_browser_action(action.model_dump())
        if not is_valid:
            trace.append({
                "phase": "VALIDATE",
                "status": "FAILED",
                "error": validation_error,
            })
            return {
                "success": False,
                "blocked": True,
                "reason": validation_error,
                "trace": trace,
            }

        trace.append({
            "phase": "VALIDATE",
            "status": "PASSED",
            "details": "Action adheres to zero-RCE policy and selector whitelist.",
        })

        # 4. APPROVAL GATE: Enforce Human-In-The-Loop
        requires_gate = action.requiresApproval or action.impactLevel in ["medium", "high"]
        if requires_gate:
            trace.append({
                "phase": "APPROVE",
                "status": "WAITING_APPROVAL",
                "details": f"Awaiting user authorization for {action.impactLevel.upper()} impact action.",
            })
            return {
                "success": True,
                "status": "APPROVAL_REQUIRED",
                "action": action.model_dump(),
                "trace": trace,
                "latency_ms": int((time.time() - start_time) * 1000),
            }

        # 5. Non-destructive action authorized for direct dispatch
        trace.append({
            "phase": "APPROVE",
            "status": "AUTO_AUTHORIZED",
            "details": "Read-only or low-impact action auto-authorized by safety policy.",
        })

        return {
            "success": True,
            "status": "DISPATCH_AUTHORIZED",
            "action": action.model_dump(),
            "trace": trace,
            "latency_ms": int((time.time() - start_time) * 1000),
        }
