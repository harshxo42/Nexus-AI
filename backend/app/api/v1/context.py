from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from backend.app.core.security import sanitize_pii, detect_prompt_injection
from backend.app.core.llm_provider import get_llm_provider

router = APIRouter()

class SummaryRequest(BaseModel):
    title: str
    url: str
    domain: str
    cleanedText: str

class SummaryResponse(BaseModel):
    title: str
    domain: str
    summary_bullets: List[str]
    word_count: int
    pii_redactions_count: int
    provider: str
    is_mock: bool
    notice: Optional[str] = None
    error: Optional[str] = None

class ExplainRequest(BaseModel):
    selectedText: str
    pageTitle: Optional[str] = None
    pageUrl: Optional[str] = None

class ExplainResponse(BaseModel):
    selectedText: str
    explanation: str
    provider: str
    is_mock: bool
    notice: Optional[str] = None
    error: Optional[str] = None

class ChatRequest(BaseModel):
    prompt: str
    contextText: str = ""
    pageTitle: Optional[str] = ""

class ChatResponse(BaseModel):
    reply: str
    provider: str
    is_mock: bool
    notice: Optional[str] = None
    error: Optional[str] = None

@router.post("/summary", response_model=SummaryResponse)
def generate_page_summary(req: SummaryRequest):
    # Security check: prompt injection
    is_threat, threat_details = detect_prompt_injection(req.cleanedText)
    if is_threat:
        raise HTTPException(status_code=400, detail=f"Security policy violation: {threat_details}")

    # Security check: PII redaction
    sanitized_text, redactions = sanitize_pii(req.cleanedText)
    words = len(sanitized_text.split())

    provider = get_llm_provider()
    llm_resp = provider.summarize(req.title, req.domain, sanitized_text)

    return SummaryResponse(
        title=req.title,
        domain=req.domain,
        summary_bullets=llm_resp.bullets,
        word_count=words,
        pii_redactions_count=sum(redactions.values()),
        provider=llm_resp.provider,
        is_mock=llm_resp.is_mock,
        notice="[LOCAL DEVELOPMENT MOCK] Generated without external AI API." if llm_resp.is_mock else None,
        error=llm_resp.raw_error,
    )

@router.post("/explain", response_model=ExplainResponse)
def explain_selected_text(req: ExplainRequest):
    if not req.selectedText.strip():
        raise HTTPException(status_code=400, detail="selectedText cannot be empty.")

    # Security check: prompt injection
    is_threat, threat_details = detect_prompt_injection(req.selectedText)
    if is_threat:
        raise HTTPException(status_code=400, detail=f"Security policy violation: {threat_details}")

    sanitized, _ = sanitize_pii(req.selectedText)
    provider = get_llm_provider()
    llm_resp = provider.explain(sanitized, req.pageTitle or "Active Webpage")

    return ExplainResponse(
        selectedText=sanitized,
        explanation=llm_resp.content,
        provider=llm_resp.provider,
        is_mock=llm_resp.is_mock,
        notice="[LOCAL DEVELOPMENT MOCK] Generated without external AI API." if llm_resp.is_mock else None,
        error=llm_resp.raw_error,
    )

@router.post("/chat", response_model=ChatResponse)
def chat_with_context(req: ChatRequest):
    if not req.prompt.strip():
        raise HTTPException(status_code=400, detail="Prompt cannot be empty.")

    is_threat, threat_details = detect_prompt_injection(req.prompt)
    if is_threat:
        raise HTTPException(status_code=400, detail=f"Security policy violation: {threat_details}")

    sanitized_context, _ = sanitize_pii(req.contextText)
    provider = get_llm_provider()
    llm_resp = provider.chat(req.prompt, sanitized_context)

    return ChatResponse(
        reply=llm_resp.content,
        provider=llm_resp.provider,
        is_mock=llm_resp.is_mock,
        notice="[LOCAL DEVELOPMENT MOCK] Generated without external AI API." if llm_resp.is_mock else None,
        error=llm_resp.raw_error,
    )
