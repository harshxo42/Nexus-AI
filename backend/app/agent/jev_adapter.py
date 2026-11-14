import os
import time
import logging
from typing import Optional
from backend.app.agent.engine import DecisionEngine, AgentState, BrowserAction
from backend.app.agent.mock_adapter import DeterministicMockDecisionAdapter

logger = logging.getLogger(__name__)

class JevDecisionAdapter:
    """
    Production Adapter for TypeSafe AI's 'Jev' System One decision engine.
    Uses 'typesafe-sdk' structured primitives (Choice, Score, Noul) when configured,
    with automatic graceful fallback to the DeterministicMockDecisionAdapter.
    """

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.getenv("TYPESAFE_API_KEY")
        self._fallback = DeterministicMockDecisionAdapter()
        self._client = None

        if self.api_key:
            try:
                from typesafe_sdk import TypeSafeClient
                self._client = TypeSafeClient(api_key=self.api_key)
                logger.info("[Nexus AI] TypeSafe AI Jev client initialized successfully.")
            except ImportError:
                logger.warning(
                    "[Nexus AI] 'typesafe-sdk' not installed. Falling back to deterministic decision engine. "
                    "Install via 'pip install typesafe-sdk'."
                )
            except Exception as e:
                logger.error(f"[Nexus AI] Error initializing TypeSafe client: {e}")
        else:
            logger.info("[Nexus AI] TYPESAFE_API_KEY not configured. Running in deterministic mock adapter mode.")

    def decide_next_action(self, state: AgentState) -> BrowserAction:
        if not self._client or not state.elements:
            return self._fallback.decide_next_action(state)

        try:
            from typesafe_sdk import Choice, Score, Noul

            # Prepare structured state snapshot for Jev
            element_criteria = {
                el.nexusId: f"Tag: <{el.tagName}> Text: '{el.text}' Selector: {el.selector}"
                for el in state.elements[:25]
            }
            element_criteria["scroll_down"] = "No element matches, scroll page down to reveal more"

            payload = {
                "user_goal": state.goal,
                "current_url": state.url,
                "page_title": state.title,
                "available_elements_count": len(state.elements),
            }

            response = self._client.system_one(
                state=payload,
                questions={
                    "chosen_element": Choice(
                        instructions="Select the element that best helps achieve the user goal.",
                        criteria=element_criteria,
                    ),
                    "is_high_impact": Noul(
                        instructions="Does executing this action cause irreversible or high-impact side effects?"
                    ),
                    "confidence": Score(
                        instructions="Rate confidence in this decision.",
                        criteria=["Low", "Moderate", "High", "Certain"],
                    ),
                },
            )

            chosen_id = response.answers.get("chosen_element")
            is_high_impact = bool(response.answers.get("is_high_impact", False))

            if chosen_id == "scroll_down" or not chosen_id:
                return BrowserAction(
                    actionId=f"jev-act-{int(time.time() * 1000)}",
                    actionType="SCROLL",
                    inputValue="down",
                    reasoning="Jev determined scrolling is required to locate the goal target.",
                    requiresApproval=False,
                    confidenceScore=0.92,
                    impactLevel="read",
                )

            matched_el = next((el for el in state.elements if el.nexusId == chosen_id), state.elements[0])
            action_type = "TYPE" if matched_el.tagName in ["input", "textarea"] else "CLICK"

            return BrowserAction(
                actionId=f"jev-act-{int(time.time() * 1000)}",
                actionType=action_type,
                targetNexusId=matched_el.nexusId,
                targetSelector=matched_el.selector,
                inputValue="Nexus query" if action_type == "TYPE" else None,
                reasoning=f"Jev System One classifier selected {matched_el.nexusId} ('{matched_el.text}').",
                requiresApproval=is_high_impact,
                confidenceScore=0.96,
                impactLevel="high" if is_high_impact else "medium",
            )
        except Exception as e:
            logger.error(f"[Nexus AI] Jev evaluation failed ({e}). Falling back to mock adapter.")
            return self._fallback.decide_next_action(state)
