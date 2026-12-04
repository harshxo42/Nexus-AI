"""
Nexus AI — Milestone 9: Job Copilot & ATS Hybrid Matcher Test Suite
Verifies:
  1. Safe file validation (<5MB, PDF/DOCX/TXT) and error handling.
  2. PII sanitization (SSN, credit card masking).
  3. Structured entity extraction (education, graduation year, experience, skills, projects).
  4. PDF, DOCX, and TXT parsing fidelity.
  5. Job Description extraction (title, company, requirements, salary, location, workplace).
  6. Explainable Hybrid Matching Engine:
     - 35% Required Skills Match
     - 15% Preferred Skills Match
     - 20% Semantic Vector Similarity (Gemini / mock 768d)
     - 15% Experience & Eligibility Checks
     - 15% Project Evidence & Context
  7. Hard eligibility gap warnings.
  8. Multi-resume comparative ranking and explanations.
  9. Grounded Application Material Generation (Cover Letter, Recruiter Email, Pitch, Q&A, Interview Prep).
  10. Job Application Tracker (CRUD, user isolation).
  11. Multi-user security isolation between Alice and Bob.
"""
import io
import pytest
from fastapi.testclient import TestClient

import pypdf
import docx

from backend.app.main import app
from backend.app.core.auth import create_access_token
from backend.app.jobs.parser import ResumeParser, ResumeParsingError
from backend.app.jobs.matcher import (
    HybridJobMatcher,
    JobDescriptionExtractor,
    JobDescriptionMatcher,
)
from backend.app.jobs.generator import ApplicationMaterialGenerator

client = TestClient(app)


@pytest.fixture(scope="module", autouse=True)
def _manage_test_client():
    with client:
        yield


# ---------------------------------------------------------------------------
# Fixtures & Helpers
# ---------------------------------------------------------------------------

@pytest.fixture
def alice_auth_headers():
    token = create_access_token(
        {"sub": "usr_alice01", "email": "alice@nexus.local", "name": "Alice Engineer"},
        expires_minutes=30,
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def bob_auth_headers():
    token = create_access_token(
        {"sub": "usr_bob02", "email": "bob@nexus.local", "name": "Bob Researcher"},
        expires_minutes=30,
    )
    return {"Authorization": f"Bearer {token}"}


SAMPLE_RESUME_TEXT = """
Jane Doe
jane.doe@example.com | (555) 234-5678 | SSN: 123-45-6789 | github.com/janedoe
Summary: Full Stack Engineer with 4 years of experience building scalable web applications.

Education:
Bachelor of Science in Computer Science, Tech University (2021)

Experience:
Software Engineer | DevCorp (2021 - Present)
- Engineered backend microservices in Python and FastAPI with PostgreSQL databases.
- Built interactive frontend user interfaces using TypeScript and React.
- Deployed containerized applications with Docker and automated CI/CD workflows.

Skills:
Python, TypeScript, React, FastAPI, PostgreSQL, Docker, Git, REST API, Tailwind CSS

Projects:
Nexus Platform
Built browser agent with pgvector semantic search and real-time streaming APIs.
"""

SAMPLE_JD_TEXT = """
Job Title: Senior Full Stack Engineer
Company: CloudPeak Technologies
Location: San Francisco, CA (Hybrid)
Salary: $140,000 - $175,000 USD per year

About the Role:
CloudPeak is looking for an experienced Full Stack Engineer with 3+ years of experience to build next-generation cloud platforms.

Minimum Qualifications:
- 3+ years of professional software engineering experience.
- Strong proficiency in Python, React, and FastAPI.
- Experience with PostgreSQL and Docker.

Preferred Qualifications:
- Familiarity with TypeScript and pgvector.
- Experience building REST API microservices.
"""


# ---------------------------------------------------------------------------
# 1. Resume Parser Tests
# ---------------------------------------------------------------------------

def test_resume_parser_file_validation():
    """Verify file extension and size constraints."""
    # Valid files
    ResumeParser.validate_file("resume.pdf", b"pdf content")
    ResumeParser.validate_file("profile.docx", b"docx content")
    ResumeParser.validate_file("bio.txt", b"text content")

    # Unsupported extension
    with pytest.raises(ResumeParsingError) as exc_info:
        ResumeParser.validate_file("malicious.exe", b"binary")
    assert "Unsupported file extension" in str(exc_info.value)

    # Exceeding 5MB
    large_bytes = b"x" * (5 * 1024 * 1024 + 10)
    with pytest.raises(ResumeParsingError) as exc_info:
        ResumeParser.validate_file("huge.pdf", large_bytes)
    assert "exceeds maximum allowable limit" in str(exc_info.value)


def test_resume_parser_pii_sanitization():
    """Verify SSN and credit card patterns are masked."""
    raw = "Applicant John Doe, SSN: 987-65-4321, Card: 4111-2222-3333-4444."
    sanitized = ResumeParser.sanitize_pii(raw)
    assert "987-65-4321" not in sanitized
    assert "[REDACTED-SSN]" in sanitized
    assert "4111-2222-3333-4444" not in sanitized
    assert "[REDACTED-CARD]" in sanitized


def test_resume_parser_structured_entity_extraction():
    """Verify entity extraction: contact, education, years exp, skills, and projects."""
    parsed = ResumeParser.extract_entities(SAMPLE_RESUME_TEXT, "Jane_Doe_Resume.txt")

    assert parsed["candidate_name"] == "Jane Doe"
    assert parsed["email"] == "jane.doe@example.com"
    assert "https://github.com/janedoe" in parsed["links"] or "github.com/janedoe" in str(parsed["links"])
    assert parsed["estimated_years_experience"] >= 3.0

    # Skills extraction
    skills = set(parsed["skills"])
    for expected in ["python", "typescript", "react", "fastapi", "postgresql", "docker"]:
        assert expected in skills

    # Education extraction
    assert len(parsed["education"]) >= 1
    edu = parsed["education"][0]
    assert edu["level"] == "Bachelor's"
    assert edu["graduation_year"] == 2021


def test_resume_parser_in_memory_docx_and_pdf():
    """Verify parser extracts text cleanly from programmatic in-memory PDF and DOCX."""
    # 1. Test DOCX
    doc = docx.Document()
    doc.add_paragraph("Alice Vance - Lead Engineer")
    doc.add_paragraph("Extensive experience with Python and Docker.")
    docx_buf = io.BytesIO()
    doc.save(docx_buf)
    docx_bytes = docx_buf.getvalue()

    parsed_docx = ResumeParser.parse_document("test.docx", docx_bytes)
    assert "Alice Vance" in parsed_docx["raw_text"]
    assert "python" in parsed_docx["parsed_data"]["skills"]

    # 2. Test PDF
    writer = pypdf.PdfWriter()
    writer.add_blank_page(width=72, height=72)
    pdf_buf = io.BytesIO()
    writer.write(pdf_buf)
    pdf_bytes = pdf_buf.getvalue()

    parsed_pdf = ResumeParser.parse_document("test.pdf", pdf_bytes)
    assert parsed_pdf["filename"] == "test.pdf"


# ---------------------------------------------------------------------------
# 2. Job Description Extractor Tests
# ---------------------------------------------------------------------------

def test_job_description_extractor():
    """Verify JD extraction: title, company, workplace type, salary, skills."""
    details = JobDescriptionExtractor.extract_job_details(SAMPLE_JD_TEXT)

    assert "Full Stack" in details["title"]
    assert "CloudPeak" in details["company"]
    assert details["workplace_type"] == "hybrid"
    assert details["min_years_experience"] == 3.0
    assert "$140,000" in (details["salary_range"] or "")

    req = set(details["required_skills"])
    for s in ["python", "react", "fastapi", "postgresql", "docker"]:
        assert s in req


# ---------------------------------------------------------------------------
# 3. Hybrid Job Matcher Tests
# ---------------------------------------------------------------------------

def test_hybrid_matcher_explainable_breakdown():
    """Verify hybrid formula score and explicit 5-component breakdown."""
    matcher = HybridJobMatcher()
    resume_data = ResumeParser.extract_entities(SAMPLE_RESUME_TEXT, "resume.txt")
    jd_data = JobDescriptionExtractor.extract_job_details(SAMPLE_JD_TEXT)

    res = matcher.match_resume_to_job(resume_data, jd_data)

    assert "match_score" in res
    assert 70.0 <= res["match_score"] <= 100.0

    breakdown = res["breakdown"]
    assert "required_skills_score" in breakdown
    assert "preferred_skills_score" in breakdown
    assert "semantic_similarity_score" in breakdown
    assert "eligibility_score" in breakdown
    assert "project_evidence_score" in breakdown

    # Check skill partitions
    assert "python" in res["matched_required_skills"]
    assert "react" in res["matched_required_skills"]
    assert len(res["tailored_bullets"]) >= 1


def test_hybrid_matcher_eligibility_warning():
    """Verify experience gap triggers warning when candidate is junior to JD requirements."""
    matcher = HybridJobMatcher()
    junior_resume = {
        "candidate_name": "Junior Dev",
        "skills": ["python", "react"],
        "estimated_years_experience": 1.0,
        "projects": [],
        "bullet_points": [],
    }
    senior_jd = {
        "title": "Principal Architect",
        "company": "BigTech",
        "min_years_experience": 7.0,
        "required_skills": ["python", "react"],
        "preferred_skills": [],
    }

    res = matcher.match_resume_to_job(junior_resume, senior_jd)
    assert len(res["eligibility_warnings"]) >= 1
    assert "Experience gap" in res["eligibility_warnings"][0]
    assert res["breakdown"]["eligibility_score"] < 100.0


def test_hybrid_matcher_multi_resume_ranking():
    """Verify ranking multiple resumes sorts by match score with rationale."""
    matcher = HybridJobMatcher()
    resumes = [
        {
            "id": "res_1",
            "name": "Frontend Resume",
            "category": "Frontend",
            "parsed_data": {
                "candidate_name": "Alice Front",
                "skills": ["react", "typescript", "tailwind css", "html", "css"],
                "estimated_years_experience": 4.0,
                "projects": [],
            },
        },
        {
            "id": "res_2",
            "name": "Backend AI Resume",
            "category": "AI / Backend",
            "parsed_data": {
                "candidate_name": "Alice AI",
                "skills": ["python", "fastapi", "react", "postgresql", "docker", "pgvector", "rag"],
                "estimated_years_experience": 5.0,
                "projects": [{"title": "Nexus AI", "description": "FastAPI React backend copilot with pgvector"}],
            },
        },
    ]

    jd_data = JobDescriptionExtractor.extract_job_details(SAMPLE_JD_TEXT)
    ranked = matcher.rank_multiple_resumes(resumes, jd_data)

    assert len(ranked) == 2
    assert ranked[0]["rank"] == 1
    assert ranked[0]["resume_id"] == "res_2"  # Backend AI resume matches FastAPI + PostgreSQL + Docker better
    assert ranked[0]["match_score"] > ranked[1]["match_score"]
    assert "Top recommendation" in ranked[0]["rank_rationale"]


def test_legacy_job_matcher_compatibility():
    """Verify backwards compatibility of JobDescriptionMatcher interface."""
    matcher = JobDescriptionMatcher()
    res = matcher.match(SAMPLE_JD_TEXT, SAMPLE_RESUME_TEXT)
    assert res["match_score"] >= 60
    assert "python" in res["matched_skills"]
    assert len(res["tailored_bullets"]) >= 1


# ---------------------------------------------------------------------------
# 4. Grounded Material Generator Tests
# ---------------------------------------------------------------------------

def test_grounded_material_generation():
    """Verify Cover Letter, Cold Email, Pitch, Q&A, and Interview Prep generation."""
    generator = ApplicationMaterialGenerator()
    resume_data = ResumeParser.extract_entities(SAMPLE_RESUME_TEXT, "resume.txt")
    jd_data = JobDescriptionExtractor.extract_job_details(SAMPLE_JD_TEXT)

    # 1. Cover letter
    cl = generator.generate("cover_letter", resume_data, jd_data)
    assert cl["material_type"] == "cover_letter"
    assert "CloudPeak" in cl["content"]
    assert "Jane Doe" in cl["content"]

    # 2. Recruiter cold email
    ce = generator.generate("cold_email", resume_data, jd_data)
    assert ce["material_type"] == "cold_email"
    assert "Subject:" in ce["content"]
    assert "Jane Doe" in ce["content"]

    # 3. Hiring Manager Pitch
    pitch = generator.generate("hiring_manager_pitch", resume_data, jd_data)
    assert pitch["material_type"] == "hiring_manager_pitch"
    assert "CloudPeak" in pitch["content"]

    # 4. Q&A answers
    qa = generator.generate("qa_answers", resume_data, jd_data)
    assert qa["material_type"] == "qa_answers"
    assert isinstance(qa["content"], list)
    assert len(qa["content"]) >= 3

    # 5. Interview Prep
    prep = generator.generate("interview_prep", resume_data, jd_data)
    assert prep["material_type"] == "interview_prep"
    assert isinstance(prep["content"], list)
    assert len(prep["content"]) >= 4


# ---------------------------------------------------------------------------
# 5. API Endpoints & User Isolation Tests
# ---------------------------------------------------------------------------

def test_api_resume_upload_and_lifecycle(alice_auth_headers):
    """Test full resume lifecycle via API: upload, get, list, delete."""
    # 1. Upload TXT resume
    file_bytes = SAMPLE_RESUME_TEXT.encode("utf-8")
    files = {"file": ("jane_doe_resume.txt", file_bytes, "text/plain")}
    data = {"name": "Jane FullStack Profile", "category": "Full Stack"}

    resp = client.post("/api/v1/jobs/resumes/upload", headers=alice_auth_headers, files=files, data=data)
    assert resp.status_code == 200
    res_data = resp.json()
    assert res_data["status"] == "success"
    resume_id = res_data["resume"]["id"]
    assert res_data["resume"]["name"] == "Jane FullStack Profile"

    # 2. List resumes
    list_resp = client.get("/api/v1/jobs/resumes", headers=alice_auth_headers)
    assert list_resp.status_code == 200
    resumes = list_resp.json()
    assert any(r["id"] == resume_id for r in resumes)

    # 3. Get single resume
    get_resp = client.get(f"/api/v1/jobs/resumes/{resume_id}", headers=alice_auth_headers)
    assert get_resp.status_code == 200
    assert get_resp.json()["name"] == "Jane FullStack Profile"

    # 4. Run match using uploaded resumeId
    match_resp = client.post(
        "/api/v1/jobs/match",
        headers=alice_auth_headers,
        json={"jobDescription": SAMPLE_JD_TEXT, "resumeId": resume_id},
    )
    assert match_resp.status_code == 200
    match_data = match_resp.json()
    assert match_data["match_score"] >= 70

    # 5. Delete resume
    del_resp = client.delete(f"/api/v1/jobs/resumes/{resume_id}", headers=alice_auth_headers)
    assert del_resp.status_code == 200
    assert del_resp.json()["status"] == "deleted"


def test_api_job_extraction_and_material_generation(alice_auth_headers):
    """Test /extract and /generate endpoints."""
    # 1. Extract endpoint
    ext_resp = client.post("/api/v1/jobs/extract", json={"text": SAMPLE_JD_TEXT})
    assert ext_resp.status_code == 200
    jd_extracted = ext_resp.json()
    assert "Full Stack" in jd_extracted["title"]

    # 2. Generate material endpoint
    gen_resp = client.post(
        "/api/v1/jobs/generate",
        headers=alice_auth_headers,
        json={
            "materialType": "cover_letter",
            "jobDescription": SAMPLE_JD_TEXT,
            "resumeData": ResumeParser.extract_entities(SAMPLE_RESUME_TEXT, "resume.txt"),
        },
    )
    assert gen_resp.status_code == 200
    assert "CloudPeak" in gen_resp.json()["content"]


def test_api_job_application_tracker(alice_auth_headers):
    """Test job application tracker CRUD: create, list, patch, delete."""
    # 1. Create tracked application
    app_payload = {
        "company": "CloudPeak Technologies",
        "role": "Senior Full Stack Engineer",
        "url": "https://cloudpeak.example.com/jobs/101",
        "match_score": 88.5,
        "status": "saved",
        "notes": "Spoke with recruiter on LinkedIn",
    }
    create_resp = client.post("/api/v1/jobs/applications", headers=alice_auth_headers, json=app_payload)
    assert create_resp.status_code == 200
    created_app = create_resp.json()["application"]
    app_id = created_app["id"]

    # 2. List applications
    list_resp = client.get("/api/v1/jobs/applications", headers=alice_auth_headers)
    assert list_resp.status_code == 200
    apps = list_resp.json()
    assert any(a["id"] == app_id for a in apps)

    # 3. Patch application status
    patch_resp = client.patch(
        f"/api/v1/jobs/applications/{app_id}",
        headers=alice_auth_headers,
        json={"status": "applied", "notes": "Application submitted via Greenhouse"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["current_status"] == "applied"

    # 4. Delete application
    del_resp = client.delete(f"/api/v1/jobs/applications/{app_id}", headers=alice_auth_headers)
    assert del_resp.status_code == 200


def test_multi_user_data_isolation(alice_auth_headers, bob_auth_headers):
    """Verify strict multi-user isolation: Bob cannot view or mutate Alice's resumes or applications."""
    # 1. Alice creates resume
    file_bytes = SAMPLE_RESUME_TEXT.encode("utf-8")
    files = {"file": ("alice_private.txt", file_bytes, "text/plain")}
    data = {"name": "Alice Private Resume", "category": "AI"}

    alice_res = client.post("/api/v1/jobs/resumes/upload", headers=alice_auth_headers, files=files, data=data)
    assert alice_res.status_code == 200
    alice_resume_id = alice_res.json()["resume"]["id"]

    # 2. Alice tracks an application
    app_res = client.post(
        "/api/v1/jobs/applications",
        headers=alice_auth_headers,
        json={"company": "SecretCorp", "role": "Lead Architect", "status": "saved"},
    )
    assert app_res.status_code == 200
    alice_app_id = app_res.json()["application"]["id"]

    # 3. Bob attempts to access Alice's resume -> 404
    bob_get_resume = client.get(f"/api/v1/jobs/resumes/{alice_resume_id}", headers=bob_auth_headers)
    assert bob_get_resume.status_code == 404

    # 4. Bob attempts to delete Alice's resume -> 404
    bob_del_resume = client.delete(f"/api/v1/jobs/resumes/{alice_resume_id}", headers=bob_auth_headers)
    assert bob_del_resume.status_code == 404

    # 5. Bob attempts to patch Alice's application -> 404
    bob_patch_app = client.patch(
        f"/api/v1/jobs/applications/{alice_app_id}",
        headers=bob_auth_headers,
        json={"status": "rejected"},
    )
    assert bob_patch_app.status_code == 404

    # 6. Bob attempts to delete Alice's application -> 404
    bob_del_app = client.delete(f"/api/v1/jobs/applications/{alice_app_id}", headers=bob_auth_headers)
    assert bob_del_app.status_code == 404

    # Clean up
    client.delete(f"/api/v1/jobs/resumes/{alice_resume_id}", headers=alice_auth_headers)
    client.delete(f"/api/v1/jobs/applications/{alice_app_id}", headers=alice_auth_headers)
