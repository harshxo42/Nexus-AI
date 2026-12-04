"""
Regression tests for Master Stabilization:
- Gemini error classification, non-retry on HTTP 400 location errors, and opt-in startup diagnostic.
- Skill alias normalization and Optum-style AI/ML resume ranking without double-counting.
- Strictly grounded application material generation and validation (no fabricated metrics/placeholders).
"""
from unittest.mock import MagicMock, patch
import httpx
import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import settings
from backend.app.core.llm_provider import (
    GeminiLLMProvider,
    GeminiProviderError,
    classify_gemini_error,
    run_gemini_startup_diagnostic,
)
from backend.app.jobs.generator import ApplicationMaterialGenerator
from backend.app.jobs.matcher import HybridJobMatcher, JobDescriptionExtractor
from backend.app.jobs.parser import ResumeParser
from backend.app.main import app


def test_gemini_diagnostics_disabled_by_default():
    assert settings.GEMINI_DIAGNOSTICS_ENABLED is False
    res = run_gemini_startup_diagnostic()
    assert res["enabled"] is False
    assert res["status"] == "skipped"


def test_classify_gemini_location_error_is_non_retryable():
    err_class, retryable, user_msg = classify_gemini_error(
        400,
        "User location is not supported for the API use.",
        "FAILED_PRECONDITION",
    )
    assert err_class == "unsupported_location"
    assert retryable is False
    assert "region" in user_msg.lower() or "location" in user_msg.lower()


def test_gemini_post_does_not_retry_http_400_location_error():
    provider = GeminiLLMProvider.__new__(GeminiLLMProvider)
    provider.api_key = "test-secret-key"
    provider._fallback = None
    provider._model = "gemini-3.5-flash-lite"

    mock_response = MagicMock()
    mock_response.status_code = 400
    mock_response.json.return_value = {
        "error": {
            "code": 400,
            "message": "User location is not supported for the API use.",
            "status": "FAILED_PRECONDITION",
        }
    }
    mock_response.text = "User location is not supported"

    mock_client = MagicMock()
    mock_client.__enter__.return_value = mock_client
    mock_client.__exit__.return_value = False
    mock_client.post.return_value = mock_response

    with patch("httpx.Client", return_value=mock_client):
        with pytest.raises(GeminiProviderError) as exc_info:
            provider._post("gemini-3.5-flash-lite", "Hello")

    assert exc_info.value.error_class == "unsupported_location"
    assert exc_info.value.retryable is False
    assert "test-secret-key" not in str(exc_info.value)
    assert mock_client.post.call_count == 1


def test_gemini_post_retries_transient_timeout_and_succeeds():
    provider = GeminiLLMProvider.__new__(GeminiLLMProvider)
    provider.api_key = "test-secret-key"
    provider._fallback = None
    provider._model = "gemini-3.5-flash-lite"

    ok_resp = MagicMock()
    ok_resp.status_code = 200
    ok_resp.json.return_value = {
        "candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": "Verified response from Gemini."}]}}]
    }

    mock_client = MagicMock()
    mock_client.__enter__.return_value = mock_client
    mock_client.__exit__.return_value = False
    mock_client.post.side_effect = [httpx.ReadTimeout("timeout"), ok_resp]

    with patch("httpx.Client", return_value=mock_client), patch("time.sleep"):
        result = provider._post("gemini-3.5-flash-lite", "Hello")

    assert result == "Verified response from Gemini."
    assert mock_client.post.call_count == 2


def test_skill_normalization_prevents_double_counting():
    text = (
        "Built GenAI and Retrieval Augmented Generation (RAG) workflows with LLMs, "
        "LangChain, LangGraph, PostgreSQL, Postgres, pgvector, REST APIs, and CI/CD."
    )
    skills = ResumeParser.extract_skills(text)
    assert "rag" in skills
    assert "retrieval augmented generation" not in skills
    assert "postgresql" in skills
    assert "postgres" not in skills
    assert "genai" in skills
    assert "llm" in skills
    assert "rest api" in skills
    assert "ci/cd" in skills


def test_optum_ai_ml_ranking_prefers_ai_ml_resume():
    optum_jd = """
    Associate AI / ML Engineer
    Company: Optum
    Location: Hyderabad, Telangana, India (Hybrid)
    Build and evaluate GenAI, LLM, and RAG applications in Python with FastAPI, LangChain, LangGraph,
    PostgreSQL, pgvector, Docker, and REST APIs.
    """
    jd_data = JobDescriptionExtractor.extract_job_details(optum_jd)
    jd_data["company"] = "Optum"
    jd_data["title"] = "Associate AI / ML Engineer"

    ai_resume = {
        "id": "ai-1",
        "name": "AI_ML_Resume",
        "category": "AI/ML",
        "parsed_data": ResumeParser.extract_entities(
            "Aarav Sharma\nB.Tech Computer Science (2022 - 2026)\n"
            "Skills: Python, GenAI, LLM, RAG, LangChain, LangGraph, FastAPI, PostgreSQL, pgvector, Docker, REST API\n"
            "Projects:\nNexus Copilot\n- Built a RAG pipeline using Python, FastAPI, LangGraph, and pgvector.\n",
            "ai_ml.txt",
        ),
    }
    frontend_resume = {
        "id": "fe-1",
        "name": "Frontend_Resume",
        "category": "Frontend",
        "parsed_data": ResumeParser.extract_entities(
            "Aarav Sharma\nB.Tech Computer Science (2022 - 2026)\n"
            "Skills: HTML, CSS, JavaScript, React, Redux, Tailwind CSS\n"
            "Projects:\nPortfolio UI\n- Built responsive React components.\n",
            "frontend.txt",
        ),
    }

    matcher = HybridJobMatcher()
    ranked = matcher.rank_multiple_resumes([frontend_resume, ai_resume], jd_data)
    assert ranked[0]["resume_id"] == "ai-1"
    assert ranked[0]["match_score"] > ranked[1]["match_score"]


def test_grounded_material_generation_has_no_fabricated_claims():
    gen = ApplicationMaterialGenerator()
    resume_data = {
        "candidate_name": "Aarav Sharma",
        "email": "aarav@example.com",
        "skills": ["python", "fastapi", "rag", "postgresql", "pgvector"],
        "bullet_points": [],
        "projects": [{"title": "Nexus AI", "description": "Built a grounded RAG assistant with FastAPI and pgvector."}],
    }
    jd_data = {
        "title": "Associate AI Engineer",
        "company": "Optum",
        "required_skills": ["python", "fastapi", "rag"],
    }

    for mtype in ("cover_letter", "cold_email", "hiring_manager_pitch"):
        out = gen.generate(mtype, resume_data, jd_data)
        text = out["content"]
        lower = text.lower()
        assert "optum" in lower
        assert "associate ai engineer" in lower
        assert "target company" not in lower
        assert "high uptime" not in lower
        assert "high deployment frequency" not in lower
        assert "my resume is attached" not in lower


def test_grounded_material_generation_requires_company_and_role():
    gen = ApplicationMaterialGenerator()
    with pytest.raises(ValueError):
        gen.generate("cover_letter", {"candidate_name": "Aarav"}, {"title": "", "company": ""})

    client = TestClient(app)
    resp = client.post(
        "/api/v1/jobs/generate",
        json={"materialType": "cover_letter", "resumeData": {"candidate_name": "Aarav", "skills": ["python"]}},
    )
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_tracker_deduplication_and_user_isolation():
    from backend.app.db.session import AsyncSessionLocal
    from backend.app.db.repository import create_job_application, list_job_applications
    from backend.app.db.models import UserModel

    async with AsyncSessionLocal() as db:
        for uid, email in [("dedup-u1", "dedup1@example.com"), ("dedup-u2", "dedup2@example.com")]:
            existing_u = await db.get(UserModel, uid)
            if not existing_u:
                db.add(UserModel(id=uid, email=email, name=uid, provider="local"))
        await db.commit()

    shared_url = "https://www.linkedin.com/jobs/view/4492272926/"
    async with AsyncSessionLocal() as db:
        a1 = await create_job_application(db, user_id="dedup-u1", company="Optum", role="Associate AI Engineer", url=shared_url, match_score=72.0)
        a2 = await create_job_application(db, user_id="dedup-u1", company="Optum", role="Associate AI Engineer", url=shared_url, match_score=85.0)
        b1 = await create_job_application(db, user_id="dedup-u2", company="Optum", role="Associate AI Engineer", url=shared_url, match_score=78.0)
        await db.commit()
        assert a1.id == a2.id
        assert a1.id != b1.id

        u1_apps = [x for x in await list_job_applications(db, user_id="dedup-u1") if x.url == shared_url]
        assert len(u1_apps) == 1
        assert u1_apps[0].match_score == 85.0
