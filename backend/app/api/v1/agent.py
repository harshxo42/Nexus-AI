"""
Nexus AI — Agent API endpoints.

Dynamically selects the appropriate Decision Engine:
- In production/runtime (uvicorn): uses GeminiDecisionAdapter when GEMINI_API_KEY is configured.
- Under pytest: automatically uses DeterministicMockDecisionAdapter to guarantee deterministic tests
  without external network latency or quota consumption.
"""
import os
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from typing import Dict, Any, List, Optional
from backend.app.agent.engine import DecisionEngine
from backend.app.agent.langgraph_agent import NexusAgentOrchestrator
from backend.app.agent.mock_adapter import DeterministicMockDecisionAdapter
from backend.app.agent.gemini_decision_adapter import GeminiDecisionAdapter
from backend.app.agent.jev_adapter import JevDecisionAdapter
from backend.app.core.config import settings

router = APIRouter()

def get_default_engine() -> DecisionEngine:
    """
    Selects the decision engine based on runtime environment:
    - Under pytest: DeterministicMockDecisionAdapter
    - Normal runtime: GeminiDecisionAdapter (if configured) or Jev / Mock
    """
    if os.getenv("PYTEST_CURRENT_TEST"):
        return DeterministicMockDecisionAdapter()
    if settings.DECISION_ENGINE == "jev":
        return JevDecisionAdapter()
    if settings.AI_PROVIDER == "gemini" and settings.GEMINI_API_KEY:
        return GeminiDecisionAdapter()
    return DeterministicMockDecisionAdapter()

orchestrator = NexusAgentOrchestrator(engine=get_default_engine())

class AgentSessionCreateRequest(BaseModel):
    goal: str
    url: str
    title: Optional[str] = "Untitled Page"

class AgentStepRequest(BaseModel):
    sessionId: Optional[str] = None
    goal: str
    url: str
    title: str = "Untitled Page"
    cleanedText: str = ""
    elements: List[Dict[str, Any]] = []

class ActionVerificationRequest(BaseModel):
    sessionId: Optional[str] = None
    actionId: str
    actionType: str = "CLICK"
    success: bool = True
    executionTimeMs: int = 0
    postActionUrl: str = ""
    domChanged: bool = False
    error: Optional[str] = None
    verifiedStateChange: Optional[str] = None

class ActionApprovalRequest(BaseModel):
    sessionId: str
    actionId: str
    approved: bool

class AgentCancelRequest(BaseModel):
    sessionId: str

@router.post("/session")
def create_agent_session(req: AgentSessionCreateRequest):
    return orchestrator.create_session(goal=req.goal, url=req.url, title=req.title)

@router.post("/step")
def execute_agent_step(req: AgentStepRequest):
    return orchestrator.run_step(req.model_dump())

@router.post("/verify")
def verify_agent_action(req: Any):
    req_data = req.model_dump() if hasattr(req, "model_dump") else dict(req)
    return orchestrator.verify_action(req_data)

@router.post("/approval")
def handle_action_approval(req: ActionApprovalRequest):
    res = orchestrator.resume_approval(session_id=req.sessionId, action_id=req.actionId, approved=req.approved)
    return {
        "sessionId": req.sessionId,
        "actionId": req.actionId,
        "approved": req.approved,
        "status": "APPROVED" if req.approved else "REJECTED",
        "resumed": res.get("resumed", True),
    }

@router.post("/cancel")
def cancel_agent_session(req: AgentCancelRequest):
    return orchestrator.cancel_session(req.sessionId)

@router.get("/session/{session_id}")
def get_agent_session_details(session_id: str):
    session = orchestrator.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail=f"Agent session '{session_id}' not found.")
    return {
        "session_id": session["sessionId"],
        "sessionId": session["sessionId"],
        "goal": session["goal"],
        "url": session["url"],
        "title": session["title"],
        "status": session["status"],
        "current_step": session["currentStep"],
        "currentStep": session["currentStep"],
        "actions": session["stepHistory"],
        "stepHistory": session["stepHistory"],
    }

@router.get("/session/{session_id}/checkpoint")
def get_session_checkpoint_details(session_id: str):
    cp = orchestrator.get_checkpoint_state(session_id)
    if not cp:
        raise HTTPException(status_code=404, detail=f"No checkpoint found for session '{session_id}'")
    return cp
