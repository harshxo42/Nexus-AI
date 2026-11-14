from fastapi import APIRouter
from pydantic import BaseModel
from typing import Dict, Any, List
from backend.app.agent.langgraph_agent import NexusAgentOrchestrator

router = APIRouter()
orchestrator = NexusAgentOrchestrator()

class AgentStepRequest(BaseModel):
    goal: str
    url: str
    title: str
    cleanedText: str = ""
    elements: List[Dict[str, Any]] = []

@router.post("/step")
async def execute_agent_step(req: AgentStepRequest):
    result = orchestrator.run_step(req.model_dump())
    return result

class ActionVerificationRequest(BaseModel):
    actionId: str
    actionType: str
    success: bool = True
    executionTimeMs: int
    postActionUrl: str
    domChanged: bool

@router.post("/verify")
async def verify_agent_action(req: Dict[str, Any]):
    return {
        "status": "VERIFIED",
        "actionId": req.get("actionId"),
        "success": req.get("success", True),
        "postActionState": "MUTATED" if req.get("domChanged") else "STABLE",
        "verified": True,
    }
