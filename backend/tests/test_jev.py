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
    adapter = JevDecisionAdapter(api_key="")
    assert adapter.provider_name == "jev-mock"
    assert adapter.is_simulated is True
    assert adapter.is_live is False

    action = adapter.decide_next_action(sample_agent_state)

    assert isinstance(action, BrowserAction)
    assert action.actionType in ["CLICK", "TYPE", "SCROLL"]
    assert action.targetNexusId is not None or action.actionType == "SCROLL"
    assert action.confidenceScore is not None
    assert isinstance(action.requiresApproval, bool)
    assert action.reasoning.startswith("[JEV-SIMULATED]")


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
    assert adapter.provider_name == "jev"
    assert adapter.is_live is True
    assert adapter.is_simulated is False


def test_mock_adapter_provider_labels():
    from backend.app.agent.mock_adapter import DeterministicMockDecisionAdapter
    adapter = DeterministicMockDecisionAdapter()
    assert adapter.provider_name == "mock"
    assert adapter.is_simulated is True
    assert adapter.is_live is False


def test_jev_simulated_blocked_in_production(sample_agent_state, monkeypatch):
    """Simulated Jev execution must fail closed when NEXUS_ENV=production."""
    from backend.app.core.config import settings
    from backend.app.agent.engine_factory import get_decision_engine

    monkeypatch.setattr(settings, "NEXUS_ENV", "production")
    monkeypatch.setattr(settings, "ALLOW_MOCK_IN_PRODUCTION", False)
    monkeypatch.setattr(settings, "TYPESAFE_API_KEY", None)

    with pytest.raises(PermissionError):
        get_decision_engine("jev-mock")

    adapter = JevDecisionAdapter(api_key="")
    with pytest.raises(RuntimeError):
        adapter.decide_next_action(sample_agent_state)


def test_engine_status_endpoint_and_switching(monkeypatch):
    """Verifies /engine-status and /engine switching without exposing API keys."""
    from fastapi.testclient import TestClient
    from backend.app.main import app
    from backend.app.api.v1 import agent as agent_api
    from backend.app.core.auth import get_current_user
    from backend.app.core.config import settings
    from backend.app.db.models import UserModel

    original_engine = agent_api.orchestrator.engine
    client = TestClient(app)

    # Unauthenticated POST /engine must require authentication
    unauth_res = client.post("/api/v1/agent/engine", json={"engine": "jev-mock"})
    assert unauth_res.status_code == 401

    app.dependency_overrides[get_current_user] = lambda: UserModel(
        id="test-user-id", email="test@nexus.local", name="Test User"
    )

    try:
        monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-secret-gemini-key")
        monkeypatch.setattr(settings, "TYPESAFE_API_KEY", None)

        # Switch to jev-mock
        res_mock = client.post("/api/v1/agent/engine", json={"engine": "jev-mock"})
        assert res_mock.status_code == 200
        body_mock = res_mock.json()
        assert body_mock["engine"] == "jev-mock"
        assert body_mock["is_simulated"] is True
        assert body_mock["is_live"] is False
        assert body_mock["status"] == "simulated"
        assert "test-secret-gemini-key" not in str(body_mock)

        # Verify Jev Live shows Not Configured in available_engines
        jev_live_opt = next(e for e in body_mock["available_engines"] if e["id"] == "jev")
        assert jev_live_opt["status"] == "not_configured"
        assert jev_live_opt["selectable"] is False

        # Switch to gemini
        res_gem = client.post("/api/v1/agent/engine", json={"engine": "gemini"})
        assert res_gem.status_code == 200
        body_gem = res_gem.json()
        assert body_gem["engine"] == "gemini"
        assert body_gem["is_live"] is True
        assert body_gem["is_simulated"] is False
        assert body_gem["status"] == "live"

        # GET /engine-status reflects current engine without requiring auth
        res_get = client.get("/api/v1/agent/engine-status")
        assert res_get.status_code == 200
        assert res_get.json()["engine"] == "gemini"

        # Invalid engine returns 400
        res_bad = client.post("/api/v1/agent/engine", json={"engine": "unknown-xyz"})
        assert res_bad.status_code == 400
    finally:
        app.dependency_overrides.pop(get_current_user, None)
        agent_api.orchestrator.set_engine(original_engine)


def test_langgraph_hitl_preserved_with_jev_mock(sample_agent_state):
    """LangGraph orchestration, policy validation and HITL approval must work with Jev Mock."""
    from langgraph.checkpoint.memory import MemorySaver
    from backend.app.agent.langgraph_agent import NexusAgentOrchestrator

    orch = NexusAgentOrchestrator(engine=JevDecisionAdapter(api_key=""), checkpointer=MemorySaver())
    session = orch.create_session(
        goal=sample_agent_state.goal,
        url=sample_agent_state.url,
        title=sample_agent_state.title,
        user_id="test-user",
    )
    step_res = orch.run_step(
        {
            "sessionId": session["sessionId"],
            "goal": sample_agent_state.goal,
            "url": sample_agent_state.url,
            "title": sample_agent_state.title,
            "elements": [el.model_dump() for el in sample_agent_state.elements],
        },
        user_id="test-user",
    )
    assert step_res["status"] == "APPROVAL_REQUIRED"
    assert step_res["action"]["requiresApproval"] is True
    assert "[JEV-SIMULATED]" in step_res["action"]["reasoning"]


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
