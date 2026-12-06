"""
Nexus AI — Phase 7: Job Copilot Accuracy & Grounding Stabilization Tests.

Covers:
- Canonical skill normalization, word boundaries, and context-aware aliases (REST API, DSA, CI/CD, OOP)
- Alternative requirement groups (Django OR Flask OR FastAPI, MySQL OR PostgreSQL, AWS OR Azure OR GCP)
- Mandatory vs preferred vs unverified vs missing skills without double-counting
- Score weights reconciliation (35% + 15% + 20% + 15% + 15% = 100%)
- Experience separation (full-time vs internship vs education dates vs projects + overlapping intervals + unknown)
- Ongoing vs completed degree wording & candidate identity separation (no filename fallback, no fabricated contact)
- Grounded cover letter & cold email generation
- UI stale-context & resume-switch invalidation invariants in JobCopilotTab.tsx
"""
from pathlib import Path
from backend.app.jobs.parser import ResumeParser
from backend.app.jobs.matcher import JobDescriptionExtractor, HybridJobMatcher
from backend.app.jobs.generator import ApplicationMaterialGenerator

REPO_ROOT = Path(__file__).resolve().parents[2]
JOB_COPILOT_TSX_PATH = REPO_ROOT / "extension" / "src" / "sidepanel" / "components" / "JobCopilotTab.tsx"


def test_skill_aliases_word_boundaries_and_no_false_positives():
    # FastAPI alone must NOT imply rest api; 'for the rest of the team' must NOT trigger rest api
    s1 = ResumeParser.extract_skills("Built services with FastAPI for the rest of the team.")
    assert "fastapi" in s1
    assert "rest api" not in s1

    # Explicit REST API aliases normalize to 'rest api' without double counting
    for variant in ("REST API", "REST APIs", "RESTful API", "RESTful APIs"):
        extracted = ResumeParser.extract_skills(f"Designed {variant} with Python.")
        assert extracted.count("rest api") == 1

    # DSA alias expands cleanly to algorithms & data structures without double counting
    dsa_skills = ResumeParser.extract_skills("Strong foundation in DSA and Object-Oriented Programming with CI/CD.")
    assert "dsa" in dsa_skills
    assert "data structures" in dsa_skills
    assert "algorithms" in dsa_skills
    assert "oop" in dsa_skills
    assert "ci/cd" in dsa_skills
    assert dsa_skills.count("algorithms") == 1


def test_alternative_requirement_groups_mandatory_preferred_and_score_weights():
    jd_text = """
    Python Developer at Acme Corp
    Requirements:
    - Strong Python and SQL skills.
    - Experience with Django, Flask, or FastAPI.
    - Database experience with MySQL or PostgreSQL.
    - Cloud deployment on AWS, Azure, or Google Cloud.
    Preferred Qualifications:
    - Docker and GitHub Actions.
    """
    jd_data = JobDescriptionExtractor.extract_job_details(jd_text)
    resume_data = ResumeParser.extract_entities(
        """
        Priya Sharma
        priya@example.com
        Experience
        Backend Engineer | 2023 - 2025
        - Built Python and FastAPI microservices backed by PostgreSQL and SQL.
        Projects
        Cloud API: Deployed FastAPI and PostgreSQL services on AWS using Docker.
        """,
        "priya_backend.pdf",
    )

    matcher = HybridJobMatcher()
    res = matcher.match_resume_to_job(resume_data, jd_data)

    # Satisfying FastAPI, PostgreSQL, and AWS satisfies all 3 alternative groups;
    # Flask, MySQL, Azure, GCP must NOT be penalized as missing_required_skills
    assert "flask" not in res["missing_required_skills"]
    assert "mysql" not in res["missing_required_skills"]
    assert "azure" not in res["missing_required_skills"]
    assert "gcp" not in res["missing_required_skills"]
    assert len(res["alternative_requirement_groups"]["satisfied"]) == 3
    assert "docker" in res["matched_preferred_skills"]

    # Weight reconciliation: 35% + 15% + 20% + 15% + 15% = 100%
    bd = res["breakdown"]
    assert sum(bd["weights"].values()) == 1.0
    contrib_sum = round(sum(bd["weighted_contributions"].values()), 1)
    assert abs(contrib_sum - res["match_score"]) <= 0.2


def test_experience_separation_overlapping_dates_and_ongoing_education():
    # Student with ongoing B.Tech (2023-2027) and academic projects only -> 0.0 professional years, ongoing degree
    student_resume = """
    Rohan Verma
    rohan@example.com
    Education
    B.Tech Computer Science, Expected graduation in 2027 (2023 - 2027)
    Projects
    Task Tracker
    - Built a FastAPI and PostgreSQL web app in 2024 - 2025.
    """
    parsed_student = ResumeParser.extract_entities(student_resume, "Nexus_Test_Backend_Resume.pdf")
    assert parsed_student["candidate_name"] == "Rohan Verma"
    assert parsed_student["professional_years_experience"] == 0.0
    assert parsed_student["estimated_years_experience"] == 0.0
    assert parsed_student["experience_status"] == "fresher_or_student"
    assert parsed_student["education"][0]["is_ongoing"] is True
    assert parsed_student["education"][0]["status"] == "ongoing"
    assert parsed_student["education"][0]["graduation_year"] == 2027

    # Academic projects must NOT satisfy a 3-year professional experience requirement
    matcher = HybridJobMatcher()
    senior_jd = JobDescriptionExtractor.extract_job_details(
        "Python Developer\nRequirements: Python, FastAPI, PostgreSQL. 3+ years of experience required."
    )
    senior_match = matcher.match_resume_to_job(parsed_student, senior_jd)
    assert senior_match["eligibility_warnings"]

    # Fresher-friendly JD must NOT penalize the student
    fresher_jd = JobDescriptionExtractor.extract_job_details(
        "Python Developer\nRequirements: Python, FastAPI, PostgreSQL. 2+ Years (Freshers Welcome)."
    )
    fresher_match = matcher.match_resume_to_job(parsed_student, fresher_jd)
    assert fresher_match["breakdown"]["eligibility_score"] == 100.0
    assert fresher_match["eligibility_warnings"] == []

    # Overlapping employment intervals must be merged without double counting
    overlap_resume = """
    Ananya Rao
    Experience
    Software Engineer, Alpha Inc (Jan 2022 - Jan 2024)
    - Built Python APIs.
    Backend Consultant, Beta LLC (Jul 2023 - Jan 2024)
    - Built PostgreSQL pipelines.
    """
    parsed_overlap = ResumeParser.extract_entities(overlap_resume, "ananya.pdf")
    # Jan 2022 -> Jan 2024 is 24 months (2.0 years), NOT 30 months
    assert parsed_overlap["professional_years_experience"] == 2.0

    # Unknown experience when no dates or explicit years exist
    unknown_resume = "Skills: Python, FastAPI, PostgreSQL"
    parsed_unknown = ResumeParser.extract_entities(unknown_resume, "My_Display_Label.pdf")
    assert parsed_unknown["experience_status"] == "unknown"
    assert parsed_unknown["professional_years_experience"] is None
    assert parsed_unknown["candidate_name"] is None
    assert parsed_unknown["candidate_name_source"] == "unavailable"


def test_grounded_materials_identity_ongoing_degree_and_no_fabrications():
    gen = ApplicationMaterialGenerator()

    # 1) Ongoing degree + missing candidate identity -> [Your Name], ongoing wording, no fabricated links/attachments
    anon_student = {
        "candidate_name": None,
        "candidate_name_source": "unavailable",
        "email": None,
        "links": [],
        "skills": ["python", "fastapi", "postgresql"],
        "education": [{"degree": "B.Tech Computer Science", "level": "Bachelor's", "graduation_year": 2027, "is_ongoing": True, "status": "ongoing"}],
        "professional_years_experience": 0.0,
        "experience_status": "fresher_or_student",
        "bullet_points": ["Built asynchronous FastAPI endpoints backed by PostgreSQL."],
        "projects": [{"title": "Nexus API", "description": "Python FastAPI backend with PostgreSQL"}],
    }
    jd = {
        "title": "Python Developer",
        "company": "Zeno HR",
        "required_skills": ["python", "fastapi", "postgresql"],
    }

    cl = gen.generate_cover_letter(anon_student, jd)
    assert "[Your Name]" in cl["content"]
    assert "Zeno HR" in cl["content"]
    assert "Python Developer" in cl["content"]
    assert "Currently pursuing" in cl["content"]
    assert "2027" in cl["content"]
    assert "estimated 2.0" not in cl["content"].lower()
    assert "my resume is attached" not in cl["content"].lower()
    assert "github.com" not in cl["content"].lower()

    email = gen.generate_recruiter_outreach(anon_student, jd)
    assert "Subject:" in email["content"]
    assert "[Your Name]" in email["content"]
    assert "Zeno HR" in email["content"]
    assert "Python Developer" in email["content"]
    assert "Currently pursuing" in email["content"]


def test_ui_exposes_all_five_weights_and_invalidates_on_resume_switch():
    tsx = JOB_COPILOT_TSX_PATH.read_text(encoding="utf-8")
    assert "Required Skills (35%)" in tsx
    assert "Preferred Skills (15%)" in tsx
    assert "Semantic Vector (20%)" in tsx
    assert "Experience (15%)" in tsx
    assert "Project Evidence (15%)" in tsx
    assert "matchRequestSeqRef" in tsx
    assert "materialRequestSeqRef" in tsx
    assert "setMatchResult(null)" in tsx
    assert "setGeneratedMaterial(null)" in tsx
