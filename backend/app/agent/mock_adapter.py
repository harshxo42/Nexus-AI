import time
from typing import Optional
from backend.app.agent.engine import DecisionEngine, AgentState, BrowserAction

class DeterministicMockDecisionAdapter:
    """
    Zero-external-dependency Decision Engine for deterministic local development,
    offline testing, and reproducible CI/CD pipelines.
    """
    provider_name: str = "mock"
    is_simulated: bool = True
    is_live: bool = False

    def decide_next_action(self, state: AgentState) -> BrowserAction:
        goal_lower = state.goal.lower()
        action_id = f"mock-act-{int(time.time() * 1000)}"

        # 0. Check if goal is marked complete or reached max steps
        if "complete" in goal_lower or "done" in goal_lower:
            return BrowserAction(
                actionId=action_id,
                actionType="COMPLETE",
                reasoning=f"Goal '{state.goal}' determined to be accomplished.",
                requiresApproval=False,
                confidenceScore=1.0,
                impactLevel="read",
            )

        # 1. Check for dropdown / select intent
        if any(kw in goal_lower for kw in ["select", "choose", "dropdown", "pick"]):
            select_el = next((el for el in state.elements if el.tagName == "select"), None)
            if select_el:
                return BrowserAction(
                    actionId=action_id,
                    actionType="SELECT",
                    targetNexusId=select_el.nexusId,
                    targetSelector=select_el.selector,
                    inputValue="option-1",
                    reasoning=f"Identified dropdown control '{select_el.nexusId}' matching selection goal.",
                    requiresApproval=False,
                    confidenceScore=0.96,
                    impactLevel="low",
                )

        # 2. Check for wait intent
        if "wait" in goal_lower:
            return BrowserAction(
                actionId=action_id,
                actionType="WAIT_FOR_ELEMENT",
                inputValue="content",
                timeoutMs=3000,
                reasoning="Waiting for dynamic DOM content to render.",
                requiresApproval=False,
                confidenceScore=0.95,
                impactLevel="read",
            )

        # 3. Check for typing/search intent
        if any(kw in goal_lower for kw in ["type", "search", "enter", "input", "fill"]):
            input_el = next(
                (el for el in state.elements if el.tagName in ["input", "textarea"] and not el.isDisabled),
                None,
            )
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

        # 4. Check for button / link clicking intent
        for el in state.elements:
            el_text = (el.text or el.accessibleName or "").lower()
            if el_text and any(word in goal_lower for word in el_text.split() if len(word) > 2):
                impact = "high" if any(w in el_text for w in ["submit", "delete", "buy", "pay", "apply", "confirm"]) else "medium"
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

        # 5. If clickable element available, pick first prominent element
        if state.elements:
            first_clickable = next(
                (el for el in state.elements if el.tagName in ["button", "a"] and not el.isDisabled),
                state.elements[0],
            )
            el_text = (first_clickable.text or "").lower()
            impact = "high" if any(w in el_text for w in ["submit", "delete", "buy", "pay", "apply", "confirm", "purchase"]) else "low"
            return BrowserAction(
                actionId=action_id,
                actionType="CLICK",
                targetNexusId=first_clickable.nexusId,
                targetSelector=first_clickable.selector,
                reasoning=f"Selected primary interactive control '{first_clickable.nexusId}' ('{first_clickable.text}') to proceed towards goal.",
                requiresApproval=impact == "high",
                confidenceScore=0.88,
                impactLevel=impact,
            )

        # 6. Default to SCROLL
        return BrowserAction(
            actionId=action_id,
            actionType="SCROLL",
            inputValue="down",
            reasoning="No actionable elements visible in viewport; scrolling down to expand action space.",
            requiresApproval=False,
            confidenceScore=0.99,
            impactLevel="read",
        )
