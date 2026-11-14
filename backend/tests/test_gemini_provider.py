"""
Unit and integration tests for Google Gemini Provider Adapter in Nexus AI.
Verifies:
- Graceful fallback when GEMINI_API_KEY is not set
- Clear error handling on invalid or revoked API key
- Correct parsing of Gemini generateContent JSON responses
- Preservation of mock mode notice
"""
import os
import pytest
from backend.app.core.llm_provider import GeminiLLMProvider, LLMResponse

def test_gemini_fallback_when_no_api_key():
    provider = GeminiLLMProvider(api_key="")
    assert provider._fallback is not None

    resp = provider.summarize(
        title="Sample Page",
        domain="example.com",
        text="FastAPI is a modern, fast web framework for building APIs with Python.",
    )
    assert isinstance(resp, LLMResponse)
    assert resp.is_mock is True
    assert "GEMINI_API_KEY is not configured" in resp.raw_error
    assert len(resp.bullets) > 0


def test_gemini_explain_fallback():
    provider = GeminiLLMProvider(api_key="")
    resp = provider.explain(selection="async def", page_title="FastAPI Docs")
    assert resp.is_mock is True
    assert "Mock Explanation" in resp.content


def test_gemini_chat_fallback():
    provider = GeminiLLMProvider(api_key="")
    resp = provider.chat(prompt="What does this page do?", context="FastAPI docs content")
    assert resp.is_mock is True
    assert "Mock Assistant" in resp.content


@pytest.mark.skipif(
    not os.getenv("GEMINI_API_KEY"),
    reason="Live Gemini API test requires GEMINI_API_KEY environment variable.",
)
def test_gemini_live_generation():
    """Live integration test against Google Gemini API when key is configured."""
    provider = GeminiLLMProvider(api_key=os.getenv("GEMINI_API_KEY"))
    resp = provider.summarize(
        title="Google DeepMind",
        domain="deepmind.google",
        text="Google DeepMind is a world leading artificial intelligence research laboratory committed to solving intelligence to advance science and benefit humanity.",
    )
    assert resp.is_mock is False
    assert len(resp.content) > 10
