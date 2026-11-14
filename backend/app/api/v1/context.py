from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional, List
from backend.app.core.security import sanitize_pii, detect_prompt_injection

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

class ExplainRequest(BaseModel):
    selectedText: str
    pageTitle: Optional[str] = None
    pageUrl: Optional[str] = None

class ExplainResponse(BaseModel):
    selectedText: str
    explanation: str

@router.post("/summary", response_model=SummaryResponse)
async def generate_page_summary(req: SummaryRequest):
    # Security check: prompt injection
    is_threat, threat_details = detect_prompt_injection(req.cleanedText)
    if is_threat:
        raise HTTPException(status_code=400, detail=f"Security violation: {threat_details}")

    # Security check: PII redaction
    sanitized_text, redactions = sanitize_pii(req.cleanedText)
    words = len(sanitized_text.split())

    bullets = [
        f"Primary context for {req.domain}: {req.title.strip()}.",
        f"Content analyzed ({words} words) with zero arbitrary script execution.",
        f"Structural excerpt: {sanitized_text[:140].strip()}...",
    ]

    return SummaryResponse(
        title=req.title,
        domain=req.domain,
        summary_bullets=bullets,
        word_count=words,
        pii_redactions_count=sum(redactions.values()),
    )

@router.post("/explain", response_model=ExplainResponse)
async def explain_selected_text(req: ExplainRequest):
    if not req.selectedText.strip():
        raise HTTPException(status_code=400, detail="selectedText cannot be empty.")

    sanitized, _ = sanitize_pii(req.selectedText)
    explanation = (
        f"The selected snippet ('{sanitized[:80]}...') defines an important conceptual boundary "
        f"in the context of '{req.pageTitle or 'the active page'}'. It establishes structural or behavioral "
        f"constraints critical to the workflow."
    )

    return ExplainResponse(
        selectedText=sanitized,
        explanation=explanation,
    )
