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

    # DSA alias expands cleanly to algorithms & data structures without redundant 'dsa' triple-counting
    dsa_skills = ResumeParser.extract_skills("Strong foundation in DSA and Object-Oriented Programming with CI/CD.")
    assert "dsa" not in dsa_skills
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


def test_section_aware_jd_excludes_marketing_ai_era_dedups_dsa_and_scores_preferred_and_experience():
    """
    Covers release-candidate issues #3 & #4:
    - Company marketing intro containing 'AI era' must NOT add 'ai' as a missing skill.
    - 'DSA' and 'data structures, algorithms' must NOT be triple-counted.
    - Preferred skills (pytest/unittest, networking, Docker, Jenkins/GitHub Actions)
      are extracted so preferred score is not falsely 100% when missing.
    - 2-4 years required vs 0.0 professional years yields 60% eligibility with rationale & warning.
    """
    jd_text = """
    About Us
    Join our team to build trusted networking infrastructure for the AI era.

    Minimum Qualifications
    - Strong Python, OOP, data structures, algorithms, DSA, asynchronous programming, and Git.
    - 2-4 years of professional software engineering experience.

    Preferred Qualifications
    - Experience with pytest/unittest, networking fundamentals, Docker, and Jenkins/GitHub Actions.
    """
    jd_data = JobDescriptionExtractor.extract_job_details(jd_text)
    assert "ai" not in jd_data["required_skills"]
    assert "ai" not in jd_data["preferred_skills"]
    assert "dsa" not in jd_data["required_skills"]
    assert "algorithms" in jd_data["required_skills"]
    assert "data structures" in jd_data["required_skills"]
    assert "pytest" in jd_data["preferred_skills"]
    assert "unittest" in jd_data["preferred_skills"]
    assert "docker" in jd_data["preferred_skills"]
    assert "jenkins" in jd_data["preferred_skills"]

    student_resume = ResumeParser.extract_entities(
        """
        Rohan Verma
        Education
        B.Tech Computer Science, Expected graduation in 2027 (2023 - 2027)
        Skills: Python, OOP, DSA, Git
        Projects
        API Service: Built Python and OOP project with Git.
        """,
        "rohan.pdf",
    )
    matcher = HybridJobMatcher()
    res = matcher.match_resume_to_job(student_resume, jd_data)
    assert "ai" not in res["missing_required_skills"]
    assert "dsa" not in res["matched_required_skills"]
    assert "algorithms" in res["matched_required_skills"]
    assert "data structures" in res["matched_required_skills"]
    assert res["breakdown"]["preferred_skills_score"] < 100.0
    assert res["breakdown"]["eligibility_score"] == 60.0
    assert res["eligibility_warnings"]
    assert "60%" in res["eligibility_rationale"]


def test_candidate_identity_consistency_rejects_inferred_email_name_in_llm_and_fallback():
    """
    Covers release-candidate issues #2 & #5:
    - Resume with email 'alex@example.com' and no name line must NOT infer 'Alex'
      from email or display label in cover letter or cold email.
    - Live LLM draft signing 'Alex' is rejected by validation so both materials
      consistently use '[Your Name]' and preserve 'alex@example.com'.
    - Avoids awkward phrases like 'zero professional years of experience'.
    """
    from unittest.mock import MagicMock
    from backend.app.core.llm_provider import LLMResponse

    parsed = ResumeParser.extract_entities(
        "alex@example.com\nEducation\nB.Tech Computer Science, graduating in 2027\nSkills: Python, FastAPI, PostgreSQL",
        "Nexus_Test_Backend_Resume.pdf",
    )
    assert parsed["candidate_name"] is None
    assert parsed["candidate_name_source"] == "unavailable"
    assert parsed["email"] == "alex@example.com"

    jd = {"title": "Python Developer", "company": "Zeno HR", "required_skills": ["python", "fastapi", "postgresql"]}
    gen = ApplicationMaterialGenerator()
    # Simulate a live Gemini provider that tries to invent 'Alex' from alex@example.com
    fake_llm = MagicMock()
    fake_llm.is_mock = False
    fake_llm.provider_name = "gemini"
    fake_llm.chat.return_value = LLMResponse(
        content="Dear Hiring Team at Zeno HR,\n\nI am excited to apply for Python Developer at Zeno HR.\n\nSincerely,\nAlex\nalex@example.com",
        provider="gemini/test",
        is_mock=False,
    )
    gen.llm = fake_llm

    cl = gen.generate_cover_letter(parsed, jd)
    email = gen.generate_recruiter_outreach(parsed, jd)
    for out in (cl, email):
        assert "[Your Name]" in out["content"]
        assert "alex@example.com" in out["content"]
        assert "\nAlex\n" not in out["content"]
        assert "zero professional years of experience" not in out["content"].lower()


def test_built_ui_materials_dropdown_invalidates_stale_material_and_blocks_copy():
    """
    Behavioral Playwright test against the built extension sidepanel (dist/index.html):
    Switching Source Resume or Material Type immediately clears generatedMaterial
    and removes stale Copy/Edit controls until Generate is clicked again.
    """
    from playwright.sync_api import sync_playwright

    dist_index = REPO_ROOT / "extension" / "dist" / "index.html"
    if not dist_index.exists():
        import pytest
        pytest.skip("extension/dist/index.html not built")

    resumes_payload = [
        {"id": "res_1", "name": "Backend Resume", "filename": "be.pdf", "category": "Backend", "skills": ["python", "fastapi"]},
        {"id": "res_2", "name": "AI ML Resume", "filename": "ai.pdf", "category": "AI / ML", "skills": ["python", "pytorch"]},
    ]
    gen_calls = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()

        def handle_api(route):
            url = route.request.url
            if url.endswith("/jobs/resumes"):
                route.fulfill(status=200, content_type="application/json", body=__import__("json").dumps(resumes_payload))
            elif url.endswith("/jobs/applications"):
                route.fulfill(status=200, content_type="application/json", body="[]")
            elif url.endswith("/jobs/generate"):
                body = route.request.post_data_json
                gen_calls.append(body.get("resumeId"))
                rid = body.get("resumeId")
                text = f"Dear Hiring Team at Zeno HR, Cover letter for Python Developer from {rid}. Sincerely, [Your Name]"
                route.fulfill(
                    status=200,
                    content_type="application/json",
                    body=__import__("json").dumps({"material_type": body.get("materialType"), "content": text, "provider": "mock", "is_mock": True}),
                )
            else:
                route.fulfill(status=200, content_type="application/json", body="{}")

        page.route("**/api/v1/**", handle_api)
        page.add_init_script("""
            window.chrome = {
                storage: { local: { get: (k, cb) => cb ? cb({}) : Promise.resolve({}), set: (v, cb) => cb ? cb() : Promise.resolve() } },
                runtime: {
                    sendMessage: (msg, cb) => {
                        if (msg.type === 'EXTRACT_JOB_DETAILS') {
                            cb({ payload: { title: 'Python Developer', company: 'Zeno HR', url: 'https://www.linkedin.com/jobs/view/4497755230/', text: 'Python Developer at Zeno HR building FastAPI and PostgreSQL backend services for cloud workloads.', source: 'linkedin-dom', confidence: 'high', missingFields: [], extractedAt: Date.now(), isComplete: true } });
                        } else {
                            cb && cb({});
                        }
                    },
                    onMessage: { addListener: () => {} }
                }
            };
        """)

        # Serve extension/dist over a tiny local route so ES module imports load cleanly
        dist_dir = REPO_ROOT / "extension" / "dist"
        def handle_ext(route):
            req_path = route.request.url.replace("https://ext.local/", "").split("?")[0] or "index.html"
            file_path = dist_dir / req_path
            if not file_path.exists():
                route.abort()
                return
            mime = "text/html" if req_path.endswith(".html") else "application/javascript" if req_path.endswith(".js") else "text/css" if req_path.endswith(".css") else "application/octet-stream"
            route.fulfill(status=200, content_type=mime, body=file_path.read_bytes())

        page.route("https://ext.local/**", handle_ext)
        page.goto("https://ext.local/index.html", wait_until="networkidle")

        # Navigate to Jobs tab -> Scan Active Tab -> Materials
        page.get_by_role("button", name="Jobs").click()
        page.get_by_role("button", name="Scan Active Tab").click()
        page.get_by_role("button", name="Materials").click()

        page.get_by_role("button", name="Generate Grounded Materials").click()
        page.wait_for_selector("text=Cover letter for Python Developer from res_1")
        assert page.get_by_role("button", name="Copy").is_visible()
        assert len(gen_calls) == 1

        # Switch Source Resume -> stale material & Copy button must vanish immediately without auto-generating
        page.get_by_label("Source Resume").select_option("res_2")
        assert page.locator("text=Cover letter for Python Developer from res_1").count() == 0
        assert page.get_by_role("button", name="Copy").count() == 0
        assert len(gen_calls) == 1

        # Generate again -> now uses res_2
        page.get_by_role("button", name="Generate Grounded Materials").click()
        page.wait_for_selector("text=Cover letter for Python Developer from res_2")
        assert len(gen_calls) == 2

        # Switch Material Type -> clears res_2 cover letter immediately
        page.get_by_label("Material Type").select_option("cold_email")
        assert page.locator("text=Cover letter for Python Developer from res_2").count() == 0
        assert page.get_by_role("button", name="Copy").count() == 0

        browser.close()
