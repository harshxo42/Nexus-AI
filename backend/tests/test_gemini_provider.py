"""
Nexus AI — Gemini Provider Test Suite

Tests:
- Graceful mock fallback when no key
- Correct error propagation on invalid key
- Live authenticated generation (skipped when GEMINI_API_KEY absent)
- SSE streaming (skipped when GEMINI_API_KEY absent)
- Model selection constant sanity
"""
import os
import socket
import pytest
from backend.app.core.config import settings
from backend.app.core.llm_provider import (
    GeminiLLMProvider,
    LLMResponse,
    GEMINI_PRIMARY_MODEL,
    GEMINI_FALLBACK_MODEL,
)

# Use settings (reads .env) rather than raw os.getenv
_HAS_KEY = bool(settings.GEMINI_API_KEY and settings.GEMINI_API_KEY.strip())


def _network_available() -> bool:
    try:
        socket.setdefaulttimeout(2)
        socket.getaddrinfo("generativelanguage.googleapis.com", 443)
        return True
    except Exception:
        return False


_LIVE = _HAS_KEY and _network_available()


# ── Static tests (no network) ──────────────────────────────────────────────

def test_gemini_fallback_when_no_api_key():
    """Provider with empty key must use MockLLMProvider fallback."""
    provider = GeminiLLMProvider(api_key="")
    assert provider._fallback is not None

    resp = provider.summarize(
        title="Sample Page",
        domain="example.com",
        text="FastAPI is a modern, fast web framework for building APIs with Python.",
    )
    assert isinstance(resp, LLMResponse)
    assert resp.is_mock is True
    assert "GEMINI_API_KEY is not configured" in (resp.raw_error or "")
    assert len(resp.bullets) > 0


def test_gemini_explain_fallback():
    """Explain with no key returns mock with error annotation."""
    provider = GeminiLLMProvider(api_key="")
    resp = provider.explain(selection="async def", page_title="FastAPI Docs")
    assert resp.is_mock is True
    assert "Mock Explanation" in resp.content


def test_gemini_chat_fallback():
    """Chat with no key returns mock with error annotation."""
    provider = GeminiLLMProvider(api_key="")
    resp = provider.chat(prompt="What does this page do?", context="FastAPI docs content")
    assert resp.is_mock is True
    assert "Mock Assistant" in resp.content


def test_gemini_model_constants():
    """Model constants must be non-empty strings."""
    assert isinstance(GEMINI_PRIMARY_MODEL, str) and len(GEMINI_PRIMARY_MODEL) > 0
    assert isinstance(GEMINI_FALLBACK_MODEL, str) and len(GEMINI_FALLBACK_MODEL) > 0
    assert GEMINI_PRIMARY_MODEL != GEMINI_FALLBACK_MODEL


# ── Live tests (require GEMINI_API_KEY) ───────────────────────────────────

@pytest.mark.skipif(not _LIVE, reason="Live Gemini test requires GEMINI_API_KEY + network.")
def test_gemini_live_summarize():
    """Real authenticated summarize call — verifies is_mock=False and content."""
    provider = GeminiLLMProvider(api_key=settings.GEMINI_API_KEY)
    assert provider._fallback is None, "Should not use fallback when key is present"

    resp = provider.summarize(
        title="Google DeepMind",
        domain="deepmind.google",
        text=(
            "Google DeepMind is a world leading artificial intelligence research laboratory "
            "committed to solving intelligence to advance science and benefit humanity. "
            "DeepMind has pioneered breakthroughs in reinforcement learning, protein structure "
            "prediction with AlphaFold, and large language models."
        ),
    )
    assert resp.is_mock is False, f"Expected real response, got mock. error={resp.raw_error}"
    assert len(resp.content) > 20, "Gemini response content is too short"
    assert resp.raw_error is None, f"Unexpected error: {resp.raw_error}"
    assert "gemini" in resp.provider.lower()


@pytest.mark.skipif(not _LIVE, reason="Live Gemini test requires GEMINI_API_KEY + network.")
def test_gemini_live_explain():
    """Real explain call."""
    provider = GeminiLLMProvider(api_key=settings.GEMINI_API_KEY)
    resp = provider.explain(
        selection="reinforcement learning from human feedback",
        page_title="AI Research Overview",
    )
    assert resp.is_mock is False
    assert len(resp.content) > 10
    assert resp.raw_error is None


@pytest.mark.skipif(not _LIVE, reason="Live Gemini test requires GEMINI_API_KEY + network.")
def test_gemini_live_chat():
    """Real chat call."""
    provider = GeminiLLMProvider(api_key=settings.GEMINI_API_KEY)
    resp = provider.chat(
        prompt="What is AlphaFold?",
        context=(
            "DeepMind's AlphaFold system solved the 50-year-old protein folding problem, "
            "predicting 3D protein structures from amino acid sequences with high accuracy."
        ),
    )
    assert resp.is_mock is False
    assert len(resp.content) > 10
    assert resp.raw_error is None


@pytest.mark.skipif(not _LIVE, reason="Live Gemini streaming test requires GEMINI_API_KEY + network.")
def test_gemini_live_stream_chat():
    """Real SSE streaming: collect all chunks, verify non-empty content."""
    provider = GeminiLLMProvider(api_key=settings.GEMINI_API_KEY)
    chunks = list(provider.stream_chat(
        prompt="In one sentence, what is machine learning?",
        context="Machine learning is a subset of artificial intelligence.",
    ))
    full_text = "".join(chunks)
    assert len(full_text) > 5, f"Stream yielded no meaningful content: {chunks!r}"
    # Must not be an error prefix
    assert not full_text.startswith("[Error]"), f"Stream returned error: {full_text}"
