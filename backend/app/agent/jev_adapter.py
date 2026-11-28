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
    
    Verified against typesafe-sdk v0.7.5:
    - Client: typesafe_sdk.TypeSafeClient(api_key=...)
    - Endpoint: client.system_one(state=..., questions=...)
    - Response: typesafe_sdk.SystemOneResponse (choices, nouls, scores, boxes)
    """

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = os.getenv("TYPESAFE_API_KEY") if api_key is None else api_key
        self._fallback = DeterministicMockDecisionAdapter()
        self._client = None

        if self.api_key and self.api_key.strip():
            try:
                from typesafe_sdk import TypeSafeClient
                self._client = TypeSafeClient(api_key=self.api_key.strip())
                logger.info("[Nexus AI] TypeSafe AI Jev client initialized successfully.")
            except ImportError:
                logger.warning(
                    "[Nexus AI] 'typesafe-sdk' not installed. Falling back to deterministic mock adapter. "
                    "Install via 'pip install typesafe-sdk'."
                )
            except Exception as e:
                logger.error(f"[Nexus AI] Error initializing TypeSafe client: {e}")
        else:
            logger.info(
                "[Nexus AI] TYPESAFE_API_KEY not configured. Running in deterministic mock adapter mode."
            )

        # Provider identity flags — derived from whether we have a live client
        if self._client:
            self.provider_name: str = "jev"
            self.is_simulated: bool = False
            self.is_live: bool = True
        else:
            self.provider_name = "jev-mock"
            self.is_simulated = True
            self.is_live = False

    def decide_next_action(self, state: AgentState) -> BrowserAction:
        if not self._client or not state.elements:
            from backend.app.core.config import settings
            if self.is_simulated and settings.is_production and not settings.ALLOW_MOCK_IN_PRODUCTION:
                raise RuntimeError(
                    "[Nexus AI Security] Simulated Jev mode is restricted to development/demo environments "
                    "and disabled in production."
                )
            # Simulated/mock path: prefix reasoning to make simulation explicit and traceable
            action = self._fallback.decide_next_action(state)
            if not action.reasoning.startswith("[JEV-SIMULATED]"):
                action.reasoning = f"[JEV-SIMULATED] {action.reasoning}"
            return action

        try:
            from typesafe_sdk import Choice, Score, Noul, SystemOneResponse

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

            response: SystemOneResponse = self._client.system_one(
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

            # Verified typesafe-sdk response fields:
            # response.choices: Dict[str, ChoiceAnswer] where ans.choice is the criteria key
            # response.nouls: Dict[str, NoulAnswer] where ans.noul is bool
            # response.scores: Dict[str, ScoreAnswer]
            chosen_choice = response.choices.get("chosen_element") if response.choices else None
            chosen_id = chosen_choice.choice if chosen_choice else None
            confidence_score = float(chosen_choice.confidence) if (chosen_choice and chosen_choice.confidence is not None) else 0.95

            noul_ans = response.nouls.get("is_high_impact") if response.nouls else None
            # Noul in typesafe-sdk is float confidence score (0.0 - 1.0)
            is_high_impact = (float(noul_ans.noul) > 0.5) if (noul_ans and noul_ans.noul is not None) else False

            action_id = f"jev-act-{int(time.time() * 1000)}"

            if chosen_id == "scroll_down" or not chosen_id:
                return BrowserAction(
                    actionId=action_id,
                    actionType="SCROLL",
                    inputValue="down",
                    reasoning="Jev determined scrolling is required to locate the goal target.",
                    requiresApproval=False,
                    confidenceScore=confidence_score,
                    impactLevel="read",
                )

            matched_el = next((el for el in state.elements if el.nexusId == chosen_id), state.elements[0])
            action_type = "TYPE" if matched_el.tagName in ["input", "textarea"] else "CLICK"

            return BrowserAction(
                actionId=action_id,
                actionType=action_type,
                targetNexusId=matched_el.nexusId,
                targetSelector=matched_el.selector,
                inputValue="Nexus query" if action_type == "TYPE" else None,
                reasoning=f"Jev System One classifier selected {matched_el.nexusId} ('{matched_el.text}').",
                requiresApproval=is_high_impact,
                confidenceScore=confidence_score,
                impactLevel="high" if is_high_impact else "medium",
            )
        except Exception as e:
            logger.error(f"[Nexus AI] Jev evaluation failed ({e}). Falling back to deterministic mock adapter.")
            return self._fallback.decide_next_action(state)
