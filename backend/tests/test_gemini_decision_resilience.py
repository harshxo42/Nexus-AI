
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import httpx
import pytest
from fastapi import HTTPException

from backend.app.agent.gemini_decision_adapter import (
    GeminiDecisionAdapter,
    GeminiDecisionUnavailable,
)
from backend.app.api.v1 import agent as agent_api


def make_state():
    return SimpleNamespace(
        goal="Scroll down once",
        title="Test Page",
        url="https://example.com",
        elements=[],
        stepHistory=[],
    )


def successful_response():
    return httpx.Response(
        200,
        json={
            "candidates": [{
                "content": {
                    "parts": [{
                        "text": (
                            '{"actionType":"SCROLL",'
                            '"inputValue":"down",'
                            '"reasoning":"Scroll once",'
                            '"confidenceScore":0.99,'
                            '"impactLevel":"low"}'
                        )
                    }]
                }
            }]
        },
    )


def mock_client():
    client = MagicMock()
    client.__enter__.return_value = client
    return client


def test_gemini_recovers_after_503():
    adapter = GeminiDecisionAdapter()
    client = mock_client()

    client.post.side_effect = [
        httpx.Response(503),
        successful_response(),
    ]

    with patch("httpx.Client", return_value=client):
        with patch("time.sleep") as sleep:
            action = adapter._call_gemini_decide(make_state())

    assert action.actionType == "SCROLL"
    assert client.post.call_count == 2
    assert sleep.call_count == 1


@pytest.mark.parametrize("status", [429, 500, 502, 503, 504])
def test_transient_failure_has_bounded_retries(status):
    adapter = GeminiDecisionAdapter()
    client = mock_client()
    client.post.return_value = httpx.Response(status)

    with patch("httpx.Client", return_value=client):
        with patch("time.sleep") as sleep:
            with pytest.raises(GeminiDecisionUnavailable):
                adapter._call_gemini_decide(make_state())

    assert client.post.call_count == 3
    assert sleep.call_count == 2


@pytest.mark.parametrize("status", [400, 401, 403, 404])
def test_permanent_errors_are_not_retried(status):
    adapter = GeminiDecisionAdapter()
    client = mock_client()
    client.post.return_value = httpx.Response(status)

    with patch("httpx.Client", return_value=client):
        with patch("time.sleep") as sleep:
            with pytest.raises(RuntimeError, match=f"HTTP {status}"):
                adapter._call_gemini_decide(make_state())

    assert client.post.call_count == 1
    sleep.assert_not_called()


def test_network_timeout_then_success():
    adapter = GeminiDecisionAdapter()
    client = mock_client()

    client.post.side_effect = [
        httpx.ReadTimeout("Simulated timeout"),
        successful_response(),
    ]

    with patch("httpx.Client", return_value=client):
        with patch("time.sleep"):
            action = adapter._call_gemini_decide(make_state())

    assert action.actionType == "SCROLL"
    assert client.post.call_count == 2


def test_long_retry_after_fails_safely():
    adapter = GeminiDecisionAdapter()
    client = mock_client()

    client.post.return_value = httpx.Response(
        503, headers={"Retry-After": "60"}
    )

    with patch("httpx.Client", return_value=client):
        with patch("time.sleep") as sleep:
            with pytest.raises(GeminiDecisionUnavailable):
                adapter._call_gemini_decide(make_state())

    assert client.post.call_count == 1
    sleep.assert_not_called()


def test_api_returns_graceful_503():
    request = agent_api.AgentStepRequest(
        goal="Scroll once",
        url="https://example.com",
    )

    with patch.object(
        agent_api.orchestrator,
        "run_step",
        side_effect=GeminiDecisionUnavailable("Temporary failure"),
    ):
        with pytest.raises(HTTPException) as error:
            agent_api.execute_agent_step(request, current_user=None)

    assert error.value.status_code == 503
    assert error.value.headers["Retry-After"] == "30"
    assert "temporarily unavailable" in error.value.detail
