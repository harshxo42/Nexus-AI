import time
from typing import Optional
from backend.app.agent.engine import DecisionEngine, AgentState, BrowserAction

class DeterministicMockDecisionAdapter:
    """
    Zero-external-dependency Decision Engine for deterministic local development,
    offline testing, and reproducible CI/CD pipelines.
    """

    def decide_next_action(self, state: AgentState) -> BrowserAction:
        goal_lower = state.goal.lower()
        action_id = f"mock-act-{int(time.time() * 1000)}"

        # 1. Check for typing/search intent
        if any(kw in goal_lower for kw in ["type", "search", "enter", "input"]):
            input_el = next((el for el in state.elements if el.tagName in ["input", "textarea"]), None)
            if input_el:
                return BrowserAction(
                    actionId=action_id,
                    actionType="TYPE",
                    targetNexusId=input_el.nexusId,
                    targetSelector=input_el.selector,
                    inputValue="Nexus AI Autonomous Agent",
                    reasoning=f"Identified text input '{input_el.nexusId}' matching user search goal '{state.goal}'.",
                    requiresApproval=False,
                    confidenceScore=0.98,
                    impactLevel="low",
                )

        # 2. Check for button / link clicking intent
        for el in state.elements:
            el_text = (el.text or "").lower()
            if el_text and any(word in goal_lower for word in el_text.split() if len(word) > 3):
                impact = "high" if any(w in el_text for w in ["submit", "delete", "buy", "pay", "apply"]) else "medium"
                return BrowserAction(
                    actionId=action_id,
                    actionType="CLICK",
                    targetNexusId=el.nexusId,
                    targetSelector=el.selector,
                    reasoning=f"Matched element '{el.nexusId}' ('{el.text}') to goal target keyword.",
                    requiresApproval=impact == "high",
                    confidenceScore=0.94,
                    impactLevel=impact,
                )

        # 3. If clickable element available, pick first prominent element
        if state.elements:
            first_clickable = next((el for el in state.elements if el.tagName in ["button", "a"]), state.elements[0])
            return BrowserAction(
                actionId=action_id,
                actionType="CLICK",
                targetNexusId=first_clickable.nexusId,
                targetSelector=first_clickable.selector,
                reasoning=f"Selected primary interactive control '{first_clickable.nexusId}' ('{first_clickable.text}') to proceed towards goal.",
                requiresApproval=False,
                confidenceScore=0.88,
                impactLevel="low",
            )

        # 4. Default to SCROLL
        return BrowserAction(
            actionId=action_id,
            actionType="SCROLL",
            inputValue="down",
            reasoning="No actionable elements visible in viewport; scrolling down to expand action space.",
            requiresApproval=False,
            confidenceScore=0.99,
            impactLevel="read",
        )
