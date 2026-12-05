"""
Nexus AI — Agent API endpoints.

Dynamically selects the appropriate Decision Engine:
- In production/runtime (uvicorn): uses GeminiDecisionAdapter when GEMINI_API_KEY is configured.
- Under pytest: automatically uses DeterministicMockDecisionAdapter to guarantee deterministic tests
  without external network latency or quota consumption.
"""
import os
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from typing import Dict, Any, List, Optional
from backend.app.agent.engine import DecisionEngine
from backend.app.agent.gemini_decision_adapter import GeminiDecisionUnavailable
from backend.app.agent.engine_factory import get_decision_engine, build_engine_status
from backend.app.agent.langgraph_agent import NexusAgentOrchestrator
from backend.app.core.auth import get_current_user, get_optional_current_user, extract_user_id
from backend.app.db.models import UserModel

router = APIRouter()


def get_default_engine() -> DecisionEngine:
    """Selects the decision engine via centralized engine factory."""
    return get_decision_engine()


orchestrator = NexusAgentOrchestrator(engine=get_default_engine())


class EngineSelectRequest(BaseModel):
    engine: str = Field(..., description="Target engine: 'gemini', 'jev-mock', 'jev', or 'mock'")


@router.get("/engine-status")
def get_engine_status(
    current_user: Optional[UserModel] = Depends(get_optional_current_user),
):
    """Returns current user's decision engine status without exposing API keys."""
    user_id = extract_user_id(current_user)
    return build_engine_status(orchestrator.get_user_engine(user_id))


@router.post("/engine")
def select_decision_engine(
    req: EngineSelectRequest,
    current_user: UserModel = Depends(get_current_user),
):
    """Switches the decision engine scoped strictly to the authenticated user."""
    user_id = extract_user_id(current_user)
    try:
        user_engine = orchestrator.set_user_engine(user_id=user_id, engine_name=req.engine)
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    return build_engine_status(user_engine)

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
def create_agent_session(
    req: AgentSessionCreateRequest,
    current_user: Optional[UserModel] = Depends(get_current_user),
):
    user_id = extract_user_id(current_user)
    return orchestrator.create_session(goal=req.goal, url=req.url, title=req.title, user_id=user_id)

@router.post("/step")
def execute_agent_step(
    req: AgentStepRequest,
    current_user: Optional[UserModel] = Depends(get_current_user),
):
    user_id = extract_user_id(current_user)
    try:
        return orchestrator.run_step(req.model_dump(), user_id=user_id)
    except GeminiDecisionUnavailable:
        raise HTTPException(
            status_code=503,
            detail="AI decision service is temporarily unavailable. Please try again later.",
            headers={"Retry-After": "30"},
        ) from None
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))

@router.post("/verify")
def verify_agent_action(
    req: ActionVerificationRequest,
    current_user: Optional[UserModel] = Depends(get_current_user),
):
    user_id = extract_user_id(current_user)
    req_data = req.model_dump() if hasattr(req, "model_dump") else dict(req)
    res = orchestrator.verify_action(req_data, user_id=user_id)
    if res.get("status") == "FORBIDDEN":
        raise HTTPException(status_code=403, detail=res.get("error", "Access denied."))
    if res.get("status") == "VERIFICATION_REJECTED":
        raise HTTPException(status_code=409, detail=res.get("error"))
    return res

@router.post("/approval")
def handle_action_approval(
    req: ActionApprovalRequest,
    current_user: Optional[UserModel] = Depends(get_current_user),
):
    user_id = extract_user_id(current_user)
    res = orchestrator.resume_approval(
        session_id=req.sessionId,
        action_id=req.actionId,
        approved=req.approved,
        user_id=user_id,
    )
    if res.get("status") == "FORBIDDEN":
        raise HTTPException(status_code=403, detail=res.get("error", "Access denied to session."))
    if res.get("resumed") is not True:
        raise HTTPException(
            status_code=409,
            detail="Approval could not be resumed safely.",
        )

    if req.approved and res.get("graphStatus") != "DISPATCH_AUTHORIZED":
        raise HTTPException(
            status_code=409,
            detail="Action was not authorized for dispatch.",
        )

    return {
        "sessionId": req.sessionId,
        "actionId": req.actionId,
        "approved": req.approved,
        "status": "APPROVED" if req.approved else "REJECTED",
        "resumed": True,
        "graphStatus": res.get("graphStatus"),
    }

@router.post("/cancel")
def cancel_agent_session(
    req: AgentCancelRequest,
    current_user: Optional[UserModel] = Depends(get_current_user),
):
    user_id = extract_user_id(current_user)
    res = orchestrator.cancel_session(req.sessionId, user_id=user_id)
    if res.get("status") == "FORBIDDEN":
        raise HTTPException(status_code=403, detail=f"Access denied: Not authorized to cancel session '{req.sessionId}'.")
    return res

@router.get("/session/{session_id}")
def get_agent_session_details(
    session_id: str,
    current_user: Optional[UserModel] = Depends(get_current_user),
):
    user_id = extract_user_id(current_user)
    session = orchestrator.get_session(session_id, user_id=user_id)
    if not session:
        raise HTTPException(
            status_code=404,
            detail=f"Agent session '{session_id}' not found or you are not authorized to view it.",
        )
    return {
        "session_id": session["sessionId"],
        "sessionId": session["sessionId"],
        "userId": session.get("userId"),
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
def get_session_checkpoint_details(
    session_id: str,
    current_user: Optional[UserModel] = Depends(get_current_user),
):
    user_id = extract_user_id(current_user)
    cp = orchestrator.get_checkpoint_state(session_id, user_id=user_id)
    if not cp:
        raise HTTPException(
            status_code=404,
            detail=f"No checkpoint found for session '{session_id}' or you are not authorized to view it.",
        )
    return cp
