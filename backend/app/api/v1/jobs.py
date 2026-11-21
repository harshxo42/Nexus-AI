from fastapi import APIRouter, Depends
from pydantic import BaseModel
from typing import Dict, Any, Optional
from backend.app.jobs.matcher import JobDescriptionMatcher
from backend.app.core.auth import get_current_user
from backend.app.db.models import UserModel

router = APIRouter()
matcher = JobDescriptionMatcher()

class JobAnalysisRequest(BaseModel):
    jobDescription: str
    resumeText: str

@router.post("/analyze")
def analyze_job_match(
    req: JobAnalysisRequest,
    current_user: Optional[UserModel] = Depends(get_current_user),
):
    result = matcher.match(req.jobDescription, req.resumeText)
    return result
