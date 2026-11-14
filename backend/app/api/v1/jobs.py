from fastapi import APIRouter
from pydantic import BaseModel
from typing import Dict, Any
from backend.app.jobs.matcher import JobDescriptionMatcher

router = APIRouter()
matcher = JobDescriptionMatcher()

class JobAnalysisRequest(BaseModel):
    jobDescription: str
    resumeText: str

@router.post("/analyze")
async def analyze_job_match(req: JobAnalysisRequest):
    result = matcher.match(req.jobDescription, req.resumeText)
    return result
