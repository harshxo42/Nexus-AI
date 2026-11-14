"""
Unit and integration tests for TypeSafe AI Jev System One Adapter.
Tests:
- Fallback to DeterministicMockDecisionAdapter when TYPESAFE_API_KEY is not configured
- Proper parsing of typesafe-sdk response types (.choices, .nouls, .scores)
- Conditional live authenticated API test (only runs when TYPESAFE_API_KEY is present)
"""
import os
import pytest
from backend.app.agent.engine import AgentState, InteractiveElement, BrowserAction
from backend.app.agent.jev_adapter import JevDecisionAdapter

@pytest.fixture
def sample_agent_state() -> AgentState:
    elements = [
        InteractiveElement(
            nexusId="nexus-btn-1",
            tagName="button",
            selector="button.apply-now",
            text="Apply Now",
            role="button",
            isVisible=True,
            isInteractive=True,
        ),
        InteractiveElement(
            nexusId="nexus-inp-1",
            tagName="input",
            selector="input#email",
            text="",
            role="textbox",
            isVisible=True,
            isInteractive=True,
        ),
    ]
    return AgentState(
        goal="Submit job application",
        url="https://careers.example.com/apply",
        title="Job Application Portal",
        elements=elements,
    )


def test_jev_adapter_fallback_mode(sample_agent_state):
    """When no API key is provided, Jev adapter must use deterministic mock fallback without crashing."""
    adapter = JevDecisionAdapter(api_key=None)
    action = adapter.decide_next_action(sample_agent_state)

    assert isinstance(action, BrowserAction)
    assert action.actionType in ["CLICK", "TYPE", "SCROLL"]
    assert action.targetNexusId is not None or action.actionType == "SCROLL"
    assert action.confidenceScore is not None
    assert isinstance(action.requiresApproval, bool)


def test_jev_adapter_sdk_structure_with_mock_client(sample_agent_state):
    """
    Simulates a typesafe-sdk SystemOneResponse to verify the response field extraction
    (.choices, .nouls, .scores) fixed in our stabilization phase.
    """
    from typesafe_sdk import ChoiceAnswer, NoulAnswer, SystemOneResponse, Usage

    class MockTypeSafeClient:
        def system_one(self, state, questions):
            return SystemOneResponse(
                model="jev-system-one-v1",
                usage=Usage(input_tokens=15, output_tokens=4),
                answers={
                    "chosen_element": ChoiceAnswer(
                        type="choice",
                        choice="nexus-btn-1",
                        confidence=0.98,
                        probabilities={"nexus-btn-1": 0.98},
                    ),
                    "is_high_impact": NoulAnswer(type="noul", noul=0.95),
                },
            )

    adapter = JevDecisionAdapter(api_key="mock-key-for-test")
    adapter._client = MockTypeSafeClient()

    action = adapter.decide_next_action(sample_agent_state)

    assert isinstance(action, BrowserAction)
    assert action.actionType == "CLICK"
    assert action.targetNexusId == "nexus-btn-1"
    assert action.targetSelector == "button.apply-now"
    assert action.requiresApproval is True  # High impact according to noul
    assert action.confidenceScore == 0.98
    assert action.impactLevel == "high"


@pytest.mark.skipif(
    not os.getenv("TYPESAFE_API_KEY"),
    reason="Live Jev integration test requires TYPESAFE_API_KEY environment variable.",
)
def test_jev_live_api_call(sample_agent_state):
    """
    Live authenticated API test against TypeSafe AI.
    Skipped unless TYPESAFE_API_KEY is configured in the environment.
    """
    api_key = os.getenv("TYPESAFE_API_KEY")
    adapter = JevDecisionAdapter(api_key=api_key)
    action = adapter.decide_next_action(sample_agent_state)

    assert isinstance(action, BrowserAction)
    assert action.actionType in ["CLICK", "TYPE", "SCROLL"]
    assert action.confidenceScore > 0.0
