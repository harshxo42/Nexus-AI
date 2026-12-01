"""
Nexus AI — Context API endpoints
Provides: summary, explain, chat (JSON + SSE streaming)
"""
import json
from fastapi import APIRouter, HTTPException, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from typing import Optional, List
from backend.app.core.security import sanitize_pii, detect_prompt_injection
from backend.app.core.llm_provider import get_llm_provider, GeminiLLMProvider
from backend.app.core.auth import get_current_user
from backend.app.db.models import UserModel

router = APIRouter()


class SummaryRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=500)
    url: str = Field(..., min_length=1, max_length=2048)
    domain: str = Field(..., min_length=1, max_length=255)
    cleanedText: str = Field(..., max_length=50000)


class SummaryResponse(BaseModel):
    title: str
    domain: str
    summary_bullets: List[str]
    word_count: int
    pii_redactions_count: int
    provider: str
    is_mock: bool
    model: Optional[str] = None
    notice: Optional[str] = None
    error: Optional[str] = None


class ExplainRequest(BaseModel):
    selectedText: str = Field(..., min_length=1, max_length=5000)
    pageTitle: Optional[str] = Field(default=None, max_length=500)
    pageUrl: Optional[str] = Field(default=None, max_length=2048)


class ExplainResponse(BaseModel):
    selectedText: str
    explanation: str
    provider: str
    is_mock: bool
    model: Optional[str] = None
    notice: Optional[str] = None
    error: Optional[str] = None


class ChatRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=4000)
    contextText: str = Field(default="", max_length=50000)
    pageTitle: Optional[str] = Field(default="", max_length=500)


class ChatResponse(BaseModel):
    reply: str
    provider: str
    is_mock: bool
    model: Optional[str] = None
    notice: Optional[str] = None
    error: Optional[str] = None


# ── Helpers ────────────────────────────────────────────────────────────────

def _mock_notice(is_mock: bool) -> Optional[str]:
    return "[LOCAL DEVELOPMENT MOCK] Generated without external AI API." if is_mock else None


# ── Endpoints ──────────────────────────────────────────────────────────────

@router.post("/summary", response_model=SummaryResponse)
def generate_page_summary(
    req: SummaryRequest,
    current_user: UserModel = Depends(get_current_user),
):
    """Summarise the active webpage using the configured LLM provider."""
    is_threat, threat_details = detect_prompt_injection(req.cleanedText)
    if is_threat:
        raise HTTPException(status_code=400, detail=f"Security policy violation: {threat_details}")

    sanitized_text, redactions = sanitize_pii(req.cleanedText)
    words = len(sanitized_text.split())

    provider = get_llm_provider()
    llm_resp = provider.summarize(req.title, req.domain, sanitized_text)

    # Extract model name from provider string (e.g. "gemini/gemini-3.5-flash-lite")
    model_name = llm_resp.provider.split("/", 1)[1] if "/" in llm_resp.provider else None
    provider_family = llm_resp.provider.split("/", 1)[0]

    return SummaryResponse(
        title=req.title,
        domain=req.domain,
        summary_bullets=llm_resp.bullets,
        word_count=words,
        pii_redactions_count=sum(redactions.values()),
        provider=provider_family,
        is_mock=llm_resp.is_mock,
        model=model_name,
        notice=_mock_notice(llm_resp.is_mock),
        error=llm_resp.raw_error,
    )


@router.post("/explain", response_model=ExplainResponse)
def explain_selected_text(
    req: ExplainRequest,
    current_user: UserModel = Depends(get_current_user),
):
    """Explain a selected text snippet in the context of the active page."""
    if not req.selectedText.strip():
        raise HTTPException(status_code=400, detail="selectedText cannot be empty.")

    is_threat, threat_details = detect_prompt_injection(req.selectedText)
    if is_threat:
        raise HTTPException(status_code=400, detail=f"Security policy violation: {threat_details}")

    sanitized, _ = sanitize_pii(req.selectedText)
    provider = get_llm_provider()
    llm_resp = provider.explain(sanitized, req.pageTitle or "Active Webpage")

    model_name = llm_resp.provider.split("/", 1)[1] if "/" in llm_resp.provider else None
    provider_family = llm_resp.provider.split("/", 1)[0]

    return ExplainResponse(
        selectedText=sanitized,
        explanation=llm_resp.content,
        provider=provider_family,
        is_mock=llm_resp.is_mock,
        model=model_name,
        notice=_mock_notice(llm_resp.is_mock),
        error=llm_resp.raw_error,
    )


@router.post("/chat", response_model=ChatResponse)
def chat_with_context(
    req: ChatRequest,
    current_user: UserModel = Depends(get_current_user),
):
    """Answer a question about the active page (non-streaming JSON response)."""
    if not req.prompt.strip():
        raise HTTPException(status_code=400, detail="Prompt cannot be empty.")

    is_threat, threat_details = detect_prompt_injection(req.prompt)
    if is_threat:
        raise HTTPException(status_code=400, detail=f"Security policy violation: {threat_details}")

    if req.contextText:
        ctx_threat, ctx_details = detect_prompt_injection(req.contextText)
        if ctx_threat:
            raise HTTPException(status_code=400, detail=f"Security policy violation in page context: {ctx_details}")

    sanitized_context, _ = sanitize_pii(req.contextText)
    provider = get_llm_provider()
    llm_resp = provider.chat(req.prompt, sanitized_context)

    model_name = llm_resp.provider.split("/", 1)[1] if "/" in llm_resp.provider else None
    provider_family = llm_resp.provider.split("/", 1)[0]

    return ChatResponse(
        reply=llm_resp.content,
        provider=provider_family,
        is_mock=llm_resp.is_mock,
        model=model_name,
        notice=_mock_notice(llm_resp.is_mock),
        error=llm_resp.raw_error,
    )


@router.post("/chat/stream")
def stream_chat(
    req: ChatRequest,
    current_user: UserModel = Depends(get_current_user),
):
    """
    Answer a question via SSE streaming (text/event-stream).
    Each chunk is emitted as:  data: <text>\\n\\n
    Final chunk:               data: [DONE]\\n\\n

    Supported providers: gemini (real streaming), mock (single chunk).
    """
    if not req.prompt.strip():
        raise HTTPException(status_code=400, detail="Prompt cannot be empty.")

    is_threat, threat_details = detect_prompt_injection(req.prompt)
    if is_threat:
        raise HTTPException(status_code=400, detail=f"Security policy violation: {threat_details}")

    if req.contextText:
        ctx_threat, ctx_details = detect_prompt_injection(req.contextText)
        if ctx_threat:
            raise HTTPException(status_code=400, detail=f"Security policy violation in page context: {ctx_details}")

    sanitized_context, _ = sanitize_pii(req.contextText)
    provider = get_llm_provider()

    def _event_generator():
        try:
            if isinstance(provider, GeminiLLMProvider):
                for chunk in provider.stream_chat(req.prompt, sanitized_context):
                    # SSE: each chunk as a data event
                    payload = json.dumps({"chunk": chunk, "provider": "gemini", "is_mock": False})
                    yield f"data: {payload}\n\n"
            else:
                # Mock: emit single chunk
                llm_resp = provider.chat(req.prompt, sanitized_context)
                payload = json.dumps({
                    "chunk": llm_resp.content,
                    "provider": llm_resp.provider,
                    "is_mock": llm_resp.is_mock,
                    "notice": _mock_notice(llm_resp.is_mock),
                })
                yield f"data: {payload}\n\n"
        except Exception as e:
            err_payload = json.dumps({"error": str(e), "provider": "gemini", "is_mock": False})
            yield f"data: {err_payload}\n\n"
        finally:
            yield "data: [DONE]\n\n"

    return StreamingResponse(
        _event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
