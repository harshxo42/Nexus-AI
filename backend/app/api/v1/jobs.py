import uuid
import logging
from typing import Dict, Any, List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import settings
from backend.app.core.auth import get_current_user, get_optional_current_user, get_or_create_user
from backend.app.db.session import get_db
from backend.app.db.models import UserModel
from backend.app.db.repository import (
    create_resume,
    get_resume,
    list_resumes,
    delete_resume,
    create_job_application,
    list_job_applications,
    get_job_application,
    update_job_application,
    delete_job_application,
)
from backend.app.jobs.parser import ResumeParser, ResumeParsingError
from backend.app.jobs.matcher import (
    HybridJobMatcher,
    JobDescriptionExtractor,
    JobDescriptionMatcher,
)
from backend.app.jobs.generator import ApplicationMaterialGenerator
from backend.app.rag.embeddings import get_embedding_provider

logger = logging.getLogger(__name__)

router = APIRouter()
hybrid_matcher = HybridJobMatcher()
legacy_matcher = JobDescriptionMatcher()
material_generator = ApplicationMaterialGenerator()


def _get_embedding_provider():
    return get_embedding_provider()


async def resolve_effective_user(
    current_user: Optional[UserModel],
    db: AsyncSession,
) -> UserModel:
    """Helper ensuring non-null user in development/testing mode."""
    if current_user:
        return current_user
    if settings.OAUTH_DEV_MODE and settings.NEXUS_ENV != "production":
        return await get_or_create_user(
            db,
            user_id="usr_alice01",
            email="alice@nexus.local",
            name="Alice Engineer",
            provider="local",
        )
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required to manage resumes and applications.",
    )


# ---------------------------------------------------------------------------
# Pydantic Schemas
# ---------------------------------------------------------------------------

class JobExtractRequest(BaseModel):
    text: str
    url: Optional[str] = None


class JobMatchRequest(BaseModel):
    jobDescription: Optional[str] = None
    jobData: Optional[Dict[str, Any]] = None
    resumeId: Optional[str] = None
    resumeText: Optional[str] = None


class GenerateMaterialRequest(BaseModel):
    materialType: str = Field(..., description="cover_letter, cold_email, hiring_manager_pitch, qa_answers, interview_prep")
    resumeId: Optional[str] = None
    resumeData: Optional[Dict[str, Any]] = None
    jobData: Optional[Dict[str, Any]] = None
    jobDescription: Optional[str] = None
    customPrompt: Optional[str] = None


class JobApplicationCreateRequest(BaseModel):
    company: str
    role: str
    url: Optional[str] = None
    location: Optional[str] = None
    workplace_type: Optional[str] = "onsite"
    salary_range: Optional[str] = None
    job_description: Optional[str] = None
    resume_id: Optional[str] = None
    match_score: Optional[float] = None
    match_breakdown: Optional[Dict[str, Any]] = None
    status: Optional[str] = "saved"
    notes: Optional[str] = None


class JobApplicationUpdateRequest(BaseModel):
    status: Optional[str] = None
    notes: Optional[str] = None
    match_score: Optional[float] = None


class JobAnalysisRequest(BaseModel):
    jobDescription: str
    resumeText: str


# ---------------------------------------------------------------------------
# 1. Resume Management Endpoints
# ---------------------------------------------------------------------------

@router.post("/resumes/upload")
async def upload_resume(
    file: UploadFile = File(...),
    name: Optional[str] = Form(None),
    category: Optional[str] = Form("General"),
    user: Optional[UserModel] = Depends(get_optional_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Upload and parse candidate resume (PDF, DOCX, TXT).
    Validates file integrity, sanitizes PII, extracts structured entities, and stores with embeddings.
    """
    effective_user = await resolve_effective_user(user, db)
    if not file.filename:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Resume filename is required.")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded resume file is empty.")

    try:
        parsed_doc = ResumeParser.parse_document(file.filename, content)
    except ResumeParsingError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.error(f"Unexpected resume parsing failure: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to parse resume document.")

    resume_id = f"res_{uuid.uuid4().hex[:12]}"
    resume_name = name or parsed_doc["parsed_data"].get("candidate_name") or file.filename.rsplit(".", 1)[0]

    # Compute embedding vector for semantic search
    exp_val = parsed_doc["parsed_data"].get("estimated_years_experience")
    exp_text = f"{exp_val} years" if exp_val is not None else "experience unspecified"
    embed_text = (
        f"Resume: {resume_name}. Category: {category}. "
        f"Skills: {', '.join(parsed_doc['parsed_data'].get('skills', []))}. "
        f"Experience: {exp_text}."
    )
    vec = _get_embedding_provider().embed_query(embed_text)

    saved_resume = await create_resume(
        db=db,
        resume_id=resume_id,
        user_id=effective_user.id,
        filename=file.filename,
        name=resume_name,
        category=category or "General",
        raw_text=parsed_doc["raw_text"],
        parsed_data=parsed_doc["parsed_data"],
        embedding_vec=vec,
    )

    return {
        "status": "success",
        "resume": {
            "id": saved_resume.id,
            "name": saved_resume.name,
            "filename": saved_resume.filename,
            "category": saved_resume.category,
            "parsed_data": saved_resume.parsed_data,
            "created_at": saved_resume.created_at.isoformat() if saved_resume.created_at else None,
        },
    }


@router.get("/resumes")
async def get_user_resumes(
    user: Optional[UserModel] = Depends(get_optional_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List all uploaded resumes belonging to the authenticated user."""
    effective_user = await resolve_effective_user(user, db)
    resumes = await list_resumes(db, user_id=effective_user.id)
    return [
        {
            "id": r.id,
            "name": r.name,
            "filename": r.filename,
            "category": r.category,
            "skills": r.parsed_data.get("skills", []),
            "candidate_name": r.parsed_data.get("candidate_name"),
            "estimated_years_experience": r.parsed_data.get("estimated_years_experience"),
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in resumes
    ]


@router.get("/resumes/{resume_id}")
async def get_single_resume(
    resume_id: str,
    user: Optional[UserModel] = Depends(get_optional_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve full details of a specific resume."""
    effective_user = await resolve_effective_user(user, db)
    resume = await get_resume(db, resume_id=resume_id, user_id=effective_user.id)
    if not resume:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")
    return {
        "id": resume.id,
        "name": resume.name,
        "filename": resume.filename,
        "category": resume.category,
        "raw_text": resume.raw_text,
        "parsed_data": resume.parsed_data,
        "created_at": resume.created_at.isoformat() if resume.created_at else None,
    }


@router.delete("/resumes/{resume_id}")
async def remove_resume(
    resume_id: str,
    user: Optional[UserModel] = Depends(get_optional_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Delete a user resume."""
    effective_user = await resolve_effective_user(user, db)
    deleted = await delete_resume(db, resume_id=resume_id, user_id=effective_user.id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")
    return {"status": "deleted", "resume_id": resume_id}


# ---------------------------------------------------------------------------
# 2. Job Extraction & Matching Engine
# ---------------------------------------------------------------------------

@router.post("/extract")
async def extract_job_details(req: JobExtractRequest):
    """Extract structured job metadata and requirements from raw description text."""
    if not req.text.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Job description text cannot be empty.")
    details = JobDescriptionExtractor.extract_job_details(req.text, url=req.url)
    return details


def _resolve_resume_parsed_data(resume: Any) -> Dict[str, Any]:
    """
    Safely upgrade legacy stored resume parsed_data in memory using raw_text
    without destructively mutating persisted user records.
    """
    parsed = dict(getattr(resume, "parsed_data", None) or {})
    raw_text = getattr(resume, "raw_text", None)
    if raw_text and ("experience_status" not in parsed or "candidate_name_source" not in parsed):
        try:
            refreshed = ResumeParser.extract_entities(raw_text, getattr(resume, "filename", "resume.txt"))
            return {**parsed, **refreshed}
        except Exception:
            pass
    return parsed


@router.post("/match")
async def match_job(
    req: JobMatchRequest,
    user: Optional[UserModel] = Depends(get_optional_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Run Hybrid Job Matching against user resumes.
    If resumeId is given, evaluates that specific resume.
    If omitted and user has multiple resumes, evaluates and ranks all resumes.
    """
    effective_user = await resolve_effective_user(user, db)

    # 1. Resolve JD data: merge extracted JD skills/metadata with explicit JobContext fields
    if req.jobDescription and req.jobDescription.strip():
        extracted_jd = JobDescriptionExtractor.extract_job_details(req.jobDescription)
        if req.jobData:
            jd_data = {**extracted_jd, **{k: v for k, v in req.jobData.items() if v}}
        else:
            jd_data = extracted_jd
    elif req.jobData:
        jd_data = dict(req.jobData)
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Either jobData or jobDescription must be provided.")

    # 2. Match single resume by ID
    if req.resumeId:
        resume = await get_resume(db, resume_id=req.resumeId, user_id=effective_user.id)
        if not resume:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Specified resume not found.")
        match_result = hybrid_matcher.match_resume_to_job(_resolve_resume_parsed_data(resume), jd_data)
        match_result["resume_id"] = resume.id
        match_result["resume_name"] = resume.name
        match_result["resume_category"] = resume.category
        return match_result

    # 3. Match from ad-hoc resumeText
    if req.resumeText:
        parsed = ResumeParser.extract_entities(req.resumeText, "resume.txt")
        return hybrid_matcher.match_resume_to_job(parsed, jd_data)

    # 4. Multi-resume ranking for user
    user_resumes = await list_resumes(db, user_id=effective_user.id)
    if not user_resumes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No resumes found in profile. Please upload a resume first or provide resumeText.",
        )

    resume_dicts = [
        {
            "id": r.id,
            "name": r.name,
            "category": r.category,
            "parsed_data": _resolve_resume_parsed_data(r),
        }
        for r in user_resumes
    ]
    ranked = hybrid_matcher.rank_multiple_resumes(resume_dicts, jd_data)
    return {
        "status": "success",
        "total_resumes_evaluated": len(ranked),
        "top_match": ranked[0] if ranked else None,
        "ranked_resumes": ranked,
    }


# ---------------------------------------------------------------------------
# 3. Grounded Application Material Generation
# ---------------------------------------------------------------------------

@router.post("/generate")
async def generate_materials(
    req: GenerateMaterialRequest,
    user: Optional[UserModel] = Depends(get_optional_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Generate company-specific, strictly grounded application materials:
    Cover Letter, Recruiter Cold Email, Hiring Manager Pitch, Application Q&A, or Interview Prep.
    """
    effective_user = await resolve_effective_user(user, db)

    # Resolve resume data
    if req.resumeData:
        resume_data = req.resumeData
    elif req.resumeId:
        resume = await get_resume(db, resume_id=req.resumeId, user_id=effective_user.id)
        if not resume:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Specified resume not found.")
        resume_data = _resolve_resume_parsed_data(resume)
    else:
        user_resumes = await list_resumes(db, user_id=effective_user.id)
        if not user_resumes:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No resume available for material generation.")
        resume_data = _resolve_resume_parsed_data(user_resumes[0])

    # Resolve JD data: combine extracted JD skills/metadata with explicit JobContext fields
    if req.jobDescription and req.jobDescription.strip():
        extracted_jd = JobDescriptionExtractor.extract_job_details(req.jobDescription)
        if req.jobData:
            jd_data = {**extracted_jd, **{k: v for k, v in req.jobData.items() if v}}
        else:
            jd_data = extracted_jd
    elif req.jobData:
        jd_data = dict(req.jobData)
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Job title, company, and description are required to generate grounded materials.",
        )

    try:
        res = material_generator.generate(
            material_type=req.materialType,
            resume_data=resume_data,
            jd_data=jd_data,
            custom_prompt=req.customPrompt,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    return res


# ---------------------------------------------------------------------------
# 4. User Job Application Tracker
# ---------------------------------------------------------------------------

@router.get("/applications")
async def get_applications(
    status: Optional[str] = None,
    user: Optional[UserModel] = Depends(get_optional_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List tracked job applications for current authenticated user."""
    effective_user = await resolve_effective_user(user, db)
    apps = await list_job_applications(db, user_id=effective_user.id, status=status)
    return [
        {
            "id": a.id,
            "company": a.company,
            "role": a.role,
            "url": a.url,
            "location": a.location,
            "workplace_type": a.workplace_type,
            "salary_range": a.salary_range,
            "match_score": a.match_score,
            "match_breakdown": a.match_breakdown,
            "status": a.status,
            "notes": a.notes,
            "resume_id": a.resume_id,
            "created_at": a.created_at.isoformat() if a.created_at else None,
            "updated_at": a.updated_at.isoformat() if a.updated_at else None,
        }
        for a in apps
    ]


@router.post("/applications")
async def add_application(
    req: JobApplicationCreateRequest,
    user: Optional[UserModel] = Depends(get_optional_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Track a new job application in the user's board."""
    effective_user = await resolve_effective_user(user, db)

    if req.resume_id is not None:
        resume = await get_resume(
            db,
            resume_id=req.resume_id,
            user_id=effective_user.id,
        )
        if not resume:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Specified resume not found.",
            )

    app = await create_job_application(
        db=db,
        user_id=effective_user.id,
        company=req.company,
        role=req.role,
        url=req.url,
        location=req.location,
        workplace_type=req.workplace_type,
        salary_range=req.salary_range,
        job_description=req.job_description,
        resume_id=req.resume_id,
        match_score=req.match_score,
        match_breakdown=req.match_breakdown,
        status=req.status or "saved",
        notes=req.notes,
    )
    return {
        "status": "created",
        "application": {
            "id": app.id,
            "company": app.company,
            "role": app.role,
            "status": app.status,
            "match_score": app.match_score,
        },
    }


@router.patch("/applications/{application_id}")
async def modify_application(
    application_id: int,
    req: JobApplicationUpdateRequest,
    user: Optional[UserModel] = Depends(get_optional_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Update job application status, notes, or match score."""
    effective_user = await resolve_effective_user(user, db)
    updates = req.model_dump(exclude_unset=True)
    updated = await update_job_application(db, application_id=application_id, user_id=effective_user.id, **updates)
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job application not found.")
    return {"status": "updated", "id": updated.id, "current_status": updated.status, "notes": updated.notes}


@router.delete("/applications/{application_id}")
async def remove_application(
    application_id: int,
    user: Optional[UserModel] = Depends(get_optional_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Delete a tracked job application."""
    effective_user = await resolve_effective_user(user, db)
    deleted = await delete_job_application(db, application_id=application_id, user_id=effective_user.id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job application not found.")
    return {"status": "deleted", "id": application_id}


# ---------------------------------------------------------------------------
# 5. Legacy Compatibility Endpoint
# ---------------------------------------------------------------------------

@router.post("/analyze")
def analyze_job_match(
    req: JobAnalysisRequest,
    current_user: Optional[UserModel] = Depends(get_optional_current_user),
):
    """Preserves backwards-compatibility with legacy analysis requests."""
    result = legacy_matcher.match(req.jobDescription, req.resumeText)
    return result
