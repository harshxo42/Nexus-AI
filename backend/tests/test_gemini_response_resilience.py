"""
Nexus AI — Milestone 10B-C: Deterministic Gemini Response & Job Generator Resilience Tests.

Verifies without network calls:
1. Multi-part Gemini REST candidate parts assembly (all text parts concatenated, not just parts[0]).
2. Empty candidates or SAFETY/RECITATION finishReason raises RuntimeError cleanly.
3. Truncated explain() output (e.g. "FastAPI") triggers bounded retry and returns complete explanation.
4. ApplicationMaterialGenerator enforces candidate name presence in cover letters, retries if missing,
   and never marks deterministic fallback output as live AI (is_mock=True, fallback_used=True).
"""
import pytest
from unittest.mock import MagicMock, patch

from backend.app.core.llm_provider import GeminiLLMProvider, LLMResponse
from backend.app.jobs.generator import ApplicationMaterialGenerator


def _make_mock_httpx_response(status_code: int, json_body: dict):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = json_body
    resp.text = str(json_body)
    return resp


def test_gemini_multipart_text_assembly():
    """Verify _post() concatenates ALL text parts from candidates[0].content.parts."""
    provider = GeminiLLMProvider(api_key="test-fake-key-for-unit-test")
    mock_resp = _make_mock_httpx_response(
        200,
        {
            "candidates": [
                {
                    "finishReason": "STOP",
                    "content": {
                        "parts": [
                            {"text": "FastAPI"},
                            {"text": " is a modern web framework built on Starlette and Pydantic."},
                        ]
                    },
                }
            ]
        },
    )

    with patch("httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client.__enter__.return_value = mock_client
        mock_client.post.return_value = mock_resp
        mock_client_cls.return_value = mock_client

        result = provider.explain("FastAPI is built on Starlette and Pydantic.", "FastAPI Docs")

    assert result.is_mock is False
    assert result.raw_error is None
    assert "FastAPI is a modern web framework built on Starlette and Pydantic." == result.content
    assert len(result.content) > 20


def test_gemini_safety_finish_reason_raises_error():
    """Verify SAFETY or empty candidates surfaces raw_error cleanly without silent mocking."""
    provider = GeminiLLMProvider(api_key="test-fake-key-for-unit-test")
    mock_resp = _make_mock_httpx_response(
        200,
        {
            "candidates": [
                {
                    "finishReason": "SAFETY",
                    "content": {"parts": []},
                }
            ]
        },
    )

    with patch("httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client.__enter__.return_value = mock_client
        mock_client.post.return_value = mock_resp
        mock_client_cls.return_value = mock_client

        result = provider.explain("Some text", "Test Page")

    assert result.is_mock is False
    assert result.raw_error is not None
    assert "SAFETY" in result.raw_error


def test_gemini_empty_candidates_raises_error():
    """Verify empty candidates array surfaces blockReason error."""
    provider = GeminiLLMProvider(api_key="test-fake-key-for-unit-test")
    mock_resp = _make_mock_httpx_response(
        200,
        {
            "candidates": [],
            "promptFeedback": {"blockReason": "OTHER"},
        },
    )

    with patch("httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client.__enter__.return_value = mock_client
        mock_client.post.return_value = mock_resp
        mock_client_cls.return_value = mock_client

        result = provider.explain("Some text", "Test Page")

    assert result.is_mock is False
    assert result.raw_error is not None
    assert "OTHER" in result.raw_error


def test_gemini_explain_truncated_response_triggers_bounded_retry():
    """Verify single-word/truncated explain() output triggers bounded retry and succeeds on retry."""
    provider = GeminiLLMProvider(api_key="test-fake-key-for-unit-test")
    truncated_resp = _make_mock_httpx_response(
        200,
        {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": "FastAPI"}]}}]},
    )
    complete_resp = _make_mock_httpx_response(
        200,
        {
            "candidates": [
                {
                    "finishReason": "STOP",
                    "content": {
                        "parts": [
                            {
                                "text": "FastAPI relies on Starlette for async HTTP routing and Pydantic for strict data validation."
                            }
                        ]
                    },
                }
            ]
        },
    )

    with patch("httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client.__enter__.return_value = mock_client
        mock_client.post.side_effect = [truncated_resp, complete_resp]
        mock_client_cls.return_value = mock_client

        result = provider.explain("FastAPI is built on Starlette and Pydantic.", "FastAPI Docs")

    assert mock_client.post.call_count == 2
    assert result.is_mock is False
    assert result.raw_error is None
    assert "Starlette" in result.content
    assert len(result.content) > 25


def test_generator_cover_letter_retries_and_enforces_candidate_name():
    """Verify cover letter generator retries if candidate name is missing and enforces completeness."""
    mock_live_llm = MagicMock()
    mock_live_llm.is_mock = False
    mock_live_llm.provider_name = "gemini"
    # First attempt omits Jane Developer; second attempt includes full letter + Jane Developer
    mock_live_llm.chat.side_effect = [
        LLMResponse(
            content="Dear Hiring Team at Nexus Corp,\n\nI am excited to apply for Senior Software Engineer. I bring deep Python and FastAPI experience." + (" " * 40),
            provider="gemini/gemini-3.5-flash-lite",
            is_mock=False,
        ),
        LLMResponse(
            content="Dear Hiring Team at Nexus Corp,\n\nI am excited to apply for Senior Software Engineer with Python and FastAPI expertise.\n\nSincerely,\nJane Developer",
            provider="gemini/gemini-3.5-flash-lite",
            is_mock=False,
        ),
    ]

    with patch("backend.app.jobs.generator.get_llm_provider", return_value=mock_live_llm):
        gen = ApplicationMaterialGenerator()
        res = gen.generate(
            "cover_letter",
            {"candidate_name": "Jane Developer", "skills": ["Python", "FastAPI"]},
            {"company": "Nexus Corp", "title": "Senior Software Engineer"},
        )

    assert mock_live_llm.chat.call_count == 2
    assert res["is_mock"] is False
    assert "Nexus Corp" in res["content"]
    assert "Jane Developer" in res["content"]


def test_generator_fallback_never_marked_as_live_ai():
    """Verify deterministic fallback after failed live AI generation is explicitly marked is_mock=True."""
    mock_live_llm = MagicMock()
    mock_live_llm.is_mock = False
    mock_live_llm.provider_name = "gemini"
    mock_live_llm.chat.return_value = LLMResponse(
        content="Error",
        provider="gemini/gemini-3.5-flash-lite",
        is_mock=False,
        raw_error="API 503 Unavailable",
    )

    with patch("backend.app.jobs.generator.get_llm_provider", return_value=mock_live_llm):
        gen = ApplicationMaterialGenerator()
        res = gen.generate(
            "cover_letter",
            {"candidate_name": "Jane Developer", "skills": ["Python", "FastAPI"]},
            {"company": "Nexus Corp", "title": "Senior Software Engineer"},
        )

    assert res["is_mock"] is True
    assert res.get("fallback_used") is True
    assert "fallback" in res["provider"]
    assert "Nexus Corp" in res["content"]
    assert "Jane Developer" in res["content"]


def test_gemini_excludes_internal_thinking_parts():
    """Verify internal thinking parts (thought=True) are excluded from user-facing output."""
    provider = GeminiLLMProvider(api_key="test-fake-key-for-unit-test")
    mock_resp = _make_mock_httpx_response(
        200,
        {
            "candidates": [
                {
                    "finishReason": "STOP",
                    "content": {
                        "parts": [
                            {"thought": True, "text": "Internal reasoning: The user wants FastAPI explained."},
                            {"text": "FastAPI is a modern Python web framework built on Starlette and Pydantic."},
                        ]
                    },
                }
            ]
        },
    )

    with patch("httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client.__enter__.return_value = mock_client
        mock_client.post.return_value = mock_resp
        mock_client_cls.return_value = mock_client

        result = provider.explain("FastAPI is built on Starlette and Pydantic.", "FastAPI Docs")

    assert result.is_mock is False
    assert "Internal reasoning" not in result.content
    assert result.content == "FastAPI is a modern Python web framework built on Starlette and Pydantic."


def test_gemini_max_tokens_short_output_raises_error():
    """Verify MAX_TOKENS with insufficient output raises error cleanly instead of returning fragment."""
    provider = GeminiLLMProvider(api_key="test-fake-key-for-unit-test")
    mock_resp = _make_mock_httpx_response(
        200,
        {
            "candidates": [
                {
                    "finishReason": "MAX_TOKENS",
                    "content": {"parts": [{"text": "FastAPI"}]},
                }
            ]
        },
    )

    with patch("httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client.__enter__.return_value = mock_client
        mock_client.post.return_value = mock_resp
        mock_client_cls.return_value = mock_client

        result = provider.explain("FastAPI is built on Starlette and Pydantic.", "FastAPI Docs")

    assert result.is_mock is False
    assert result.raw_error is not None
    assert "MAX_TOKENS" in result.raw_error
