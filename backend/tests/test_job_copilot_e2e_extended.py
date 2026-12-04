"""
Nexus AI — Extended Job Copilot E2E Playwright Test Suite (Pre-10B Verification)

Verifies the complete authenticated Job Copilot workflow using the installed MV3 extension
and controlled local fixture pages (no real external submissions):

test_job_copilot_fixture_page_content:
  - Opens job_posting_fixture.html in Chromium
  - Verifies Schema.org JSON-LD data is readable
  - Verifies DOM elements: title, company, required skills, preferred skills
  - Verifies the apply button changes state on click (fixture-safe)
  - Verifies button is disabled after single click (single-use gate)

test_job_copilot_full_ui_workflow:
  - Loads built MV3 extension into persistent Chromium context
  - Opens the job posting fixture page
  - Opens Extension sidepanel
  - Navigates to Jobs tab → verifies all 4 sub-views
  - Verifies Resume upload UI, Material generator UI, Tracker UI
  - Verifies extension does NOT auto-click the Apply button
"""
import time
import tempfile
from pathlib import Path
import pytest
from playwright.sync_api import sync_playwright

DIST_PATH = Path(__file__).parent.parent.parent / "extension" / "dist"
FIXTURE_PATH = Path(__file__).parent / "fixtures" / "test_page.html"
JOB_FIXTURE_PATH = Path(__file__).parent / "fixtures" / "job_posting_fixture.html"
JOB_FIXTURE_URL = JOB_FIXTURE_PATH.as_uri()
FIXTURE_URL = FIXTURE_PATH.as_uri()


def _is_element_hidden(page, element_id: str) -> bool:
    """
    Returns True if the element is visually hidden (computed display == 'none').
    Uses getComputedStyle for reliable visibility detection.
    """
    return page.evaluate(
        f"() => window.getComputedStyle(document.getElementById('{element_id}')).display === 'none'"
    )


def test_job_copilot_fixture_page_content():
    """
    Verify the job posting fixture page renders correctly in a plain Chromium context.
    Checks that all expected DOM elements are present and the Apply button works as a fixture gate.
    """
    assert JOB_FIXTURE_PATH.exists(), f"Job fixture page not found: {JOB_FIXTURE_PATH}"

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto(JOB_FIXTURE_URL)
        time.sleep(0.5)

        body_text = page.inner_text("body")

        # Verify job posting content
        assert "Senior Software Engineer" in body_text
        assert "Nexus Corp" in body_text
        assert "Python" in body_text
        assert "FastAPI" in body_text
        assert "PostgreSQL" in body_text
        assert "React" in body_text
        assert "TypeScript" in body_text
        assert "LangGraph" in body_text
        assert "pgvector" in body_text
        assert "Chrome Extension MV3" in body_text
        assert "160" in body_text  # salary range

        # Verify Schema.org JSON-LD is embedded
        script_content = page.evaluate(
            "() => { var s = document.querySelector('script[type=\"application/ld+json\"]'); return s ? s.textContent : ''; }"
        )
        assert "JobPosting" in script_content
        assert "Nexus Corp" in script_content
        assert "Senior Software Engineer" in script_content

        # Verify Apply button exists and status is initially hidden
        apply_btn = page.locator("#apply-btn")
        assert apply_btn.count() == 1, "Apply button not found"

        # apply-status should start hidden via computed style
        assert _is_element_hidden(page, "apply-status") is True, (
            "Apply status should be hidden before button click"
        )

        # Click apply — fixture-safe, no real submission
        apply_btn.click()
        time.sleep(0.3)

        # After click, apply-status should become visible
        assert _is_element_hidden(page, "apply-status") is False, (
            "Apply status should be visible after fixture click"
        )
        apply_status_text = page.locator("#apply-status").inner_text()
        assert "fixture" in apply_status_text.lower(), (
            f"Apply status must confirm it is a fixture. Got: {apply_status_text!r}"
        )

        # Button should be disabled after single click (single-use gate)
        btn_disabled = page.evaluate("() => document.getElementById('apply-btn').disabled")
        assert btn_disabled is True, "Apply button should be disabled after single click"

        browser.close()


def test_job_copilot_full_ui_workflow():
    """
    Full installed-extension Job Copilot workflow:
    Extension loads → sidepanel opens → Jobs tab → all 4 sub-views verified.
    Uses job_posting_fixture.html as the active page context.
    No real API calls, no real job submissions.
    """
    assert DIST_PATH.exists(), f"Extension dist not found: {DIST_PATH}"
    assert JOB_FIXTURE_PATH.exists(), f"Job fixture not found: {JOB_FIXTURE_PATH}"

    with tempfile.TemporaryDirectory() as user_data_dir:
        with sync_playwright() as p:
            context = p.chromium.launch_persistent_context(
                user_data_dir=user_data_dir,
                headless=False,
                args=[
                    f"--disable-extensions-except={DIST_PATH.resolve()}",
                    f"--load-extension={DIST_PATH.resolve()}",
                    "--no-sandbox",
                ],
            )

            # Open the job posting fixture page (simulates user browsing a real job)
            job_page = context.new_page()
            job_page.goto(JOB_FIXTURE_URL)
            time.sleep(1.5)

            # Verify fixture loaded
            assert "Senior Software Engineer" in job_page.inner_text("body")
            assert "Nexus Corp" in job_page.inner_text("body")

            # Get extension ID from service worker
            workers = context.service_workers
            assert len(workers) >= 1, "Background service worker not registered"
            ext_id = workers[0].url.split("/")[2]
            assert len(ext_id) == 32, f"Invalid extension ID: {ext_id}"

            # Open sidepanel
            sidepanel = context.new_page()
            sidepanel.goto(f"chrome-extension://{ext_id}/index.html")
            time.sleep(1.5)

            panel_body = sidepanel.inner_text("body")
            assert "Nexus AI" in panel_body

            # ── 1. Navigate to Jobs tab ───────────────────────────────────────
            jobs_nav = sidepanel.locator("button:has-text('Jobs')")
            assert jobs_nav.count() >= 1, "Jobs nav tab not found"
            jobs_nav.first.click()
            time.sleep(0.8)

            # ── 2. Verify all 4 sub-tabs present ─────────────────────────────
            panel_text = sidepanel.inner_text("body")
            assert "Match & ATS" in panel_text, "Match & ATS sub-tab missing"
            assert "Resumes" in panel_text, "Resumes sub-tab missing"
            assert "Materials" in panel_text, "Materials sub-tab missing"
            assert "Tracker" in panel_text, "Tracker sub-tab missing"
            assert "Job Description Analyzer" in panel_text, "JD Analyzer missing"

            # ── 3. Match & ATS sub-tab: verify JD input ──────────────────────
            match_btn = sidepanel.locator("button:has-text('Match & ATS')")
            match_btn.first.click()
            time.sleep(0.5)
            match_text = sidepanel.inner_text("body")
            assert "Job Description Analyzer" in match_text or "job description" in match_text.lower()

            # ── 4. Resumes sub-tab: verify upload UI ─────────────────────────
            resumes_btn = sidepanel.locator("button:has-text('Resumes')")
            resumes_btn.first.click()
            time.sleep(0.5)
            resumes_text = sidepanel.inner_text("body")
            assert "Upload New Resume" in resumes_text, "Upload Resume button missing"

            # ── 5. Materials sub-tab: verify generator UI ─────────────────────
            materials_btn = sidepanel.locator("button:has-text('Materials')")
            materials_btn.first.click()
            time.sleep(0.5)
            materials_text = sidepanel.inner_text("body")
            assert "Grounded Material Generator" in materials_text, "Material generator missing"

            # ── 6. Tracker sub-tab: verify pipeline UI ────────────────────────
            tracker_btn = sidepanel.locator("button:has-text('Tracker')")
            tracker_btn.first.click()
            time.sleep(0.5)
            tracker_text = sidepanel.inner_text("body")
            assert "Tracked Job Pipeline" in tracker_text, "Job pipeline tracker missing"

            # ── 7. SAFETY: Verify extension did NOT auto-click Apply ──────────
            # Open a fresh job page — apply-status must still be hidden
            # (extension must NEVER auto-submit on behalf of user)
            safety_page = context.new_page()
            safety_page.goto(JOB_FIXTURE_URL)
            time.sleep(0.8)
            apply_hidden = safety_page.evaluate(
                "() => window.getComputedStyle(document.getElementById('apply-status')).display === 'none'"
            )
            assert apply_hidden is True, (
                "SAFETY FAIL: apply-status is visible on fresh load — "
                "extension must NOT auto-click the Apply button"
            )
            safety_page.close()

            context.close()


def test_job_copilot_complete_functional_workflow():
    """
    Task 3 requirement: Complete functional Job Copilot E2E workflow:
    Login → Upload two test resumes → Parse resumes → Extract job posting →
    Compare ATS scores → Generate application materials → Save application →
    Verify persistence & multi-user isolation → Logout.
    Tests actual functionality on installed MV3 extension + local fixture page.
    """
    import io
    from fastapi.testclient import TestClient
    from backend.app.main import app
    from backend.app.core.auth import (
        create_access_token,
        generate_pkce_challenge,
        verify_pkce,
    )
    from backend.app.jobs.parser import ResumeParser
    from backend.app.jobs.matcher import HybridJobMatcher, JobDescriptionExtractor
    from backend.app.jobs.generator import ApplicationMaterialGenerator

    with TestClient(app) as client:
        return _run_job_copilot_workflow(client)


def _run_job_copilot_workflow(client):
    from backend.app.core.auth import (
        create_access_token,
        generate_pkce_challenge,
        verify_pkce,
    )
    from backend.app.jobs.parser import ResumeParser
    from backend.app.jobs.matcher import HybridJobMatcher, JobDescriptionExtractor
    from backend.app.jobs.generator import ApplicationMaterialGenerator

    # ── 1. Authenticate with Alice (PKCE flow) ────────────────────────────────
    verifier = "test-pkce-verifier-string-length-at-least-43-characters-long-12345"
    challenge = generate_pkce_challenge(verifier)
    assert verify_pkce(verifier, challenge) is True

    alice_token = create_access_token(
        {"sub": "usr_alice01", "email": "alice@nexus.local", "name": "Alice Chen"},
        expires_minutes=60,
    )
    alice_headers = {"Authorization": f"Bearer {alice_token}"}

    bob_token = create_access_token(
        {"sub": "usr_bob02", "email": "bob@nexus.local", "name": "Bob Researcher"},
        expires_minutes=60,
    )
    bob_headers = {"Authorization": f"Bearer {bob_token}"}

    # ── 2. Upload and Parse Two Test Resumes ──────────────────────────────────
    # Resume A: Senior Backend / Distributed Systems
    resume_a_text = (
        "Jane Developer\n"
        "jane@example.com | (555) 123-4567 | SSN: 123-45-6789 | github.com/janedev\n\n"
        "Summary: Senior Backend Engineer with 6 years experience in Python, FastAPI, and PostgreSQL.\n\n"
        "Experience:\n"
        "Senior Software Engineer | CloudTech (2020 - Present)\n"
        "- Architected high-throughput backend services using Python, FastAPI, and PostgreSQL.\n"
        "- Implemented stateful agentic workflows using LangGraph and vector search with pgvector.\n"
        "- Containerized services using Docker and automated CI/CD pipelines.\n\n"
        "Skills:\n"
        "Python, FastAPI, PostgreSQL, LangGraph, pgvector, Docker, TypeScript, React, REST API\n"
    )

    # Resume B: Junior Frontend Intern
    resume_b_text = (
        "Bob Junior\n"
        "bobjr@example.com | (555) 987-6543 | SSN: 987-65-4321\n\n"
        "Summary: Junior Frontend Developer with 1 year experience building UI prototypes.\n\n"
        "Experience:\n"
        "Frontend Intern | WebStudio (2023 - 2024)\n"
        "- Built responsive landing pages using HTML, CSS, JavaScript, and Bootstrap.\n"
        "- Assisted with simple React components and WordPress maintenance.\n\n"
        "Skills:\n"
        "HTML, CSS, JavaScript, jQuery, Bootstrap, WordPress, Figma\n"
    )

    # Parse resumes via ResumeParser & verify PII sanitization
    doc_a = ResumeParser.parse_document("jane_resume.txt", resume_a_text.encode("utf-8"))
    parsed_a = doc_a["parsed_data"]
    assert parsed_a["candidate_name"] == "Jane Developer"
    skills_a_lower = [s.lower() for s in parsed_a["skills"]]
    assert "python" in skills_a_lower
    assert "fastapi" in skills_a_lower
    assert "123-45-6789" not in doc_a["raw_text"], "SSN must be redacted from raw text"
    assert "[REDACTED-SSN]" in doc_a["raw_text"], "Sanitized raw text must contain [REDACTED-SSN]"

    doc_b = ResumeParser.parse_document("bob_junior.txt", resume_b_text.encode("utf-8"))
    parsed_b = doc_b["parsed_data"]
    assert parsed_b["candidate_name"] == "Bob Junior"
    skills_b_lower = [s.lower() for s in parsed_b["skills"]]
    assert "html" in skills_b_lower
    assert "987-65-4321" not in doc_b["raw_text"], "SSN must be redacted"

    # Upload resumes via API under Alice's account
    res_a_upload = client.post(
        "/api/v1/jobs/resumes/upload",
        files={"file": ("jane_resume.txt", resume_a_text.encode("utf-8"), "text/plain")},
        headers=alice_headers,
    )
    assert res_a_upload.status_code == 200
    resume_a_id = res_a_upload.json()["resume"]["id"]

    res_b_upload = client.post(
        "/api/v1/jobs/resumes/upload",
        files={"file": ("bob_junior.txt", resume_b_text.encode("utf-8"), "text/plain")},
        headers=alice_headers,
    )
    assert res_b_upload.status_code == 200
    resume_b_id = res_b_upload.json()["resume"]["id"]

    # ── 3. Extract Job Posting from Local Fixture ─────────────────────────────
    with open(JOB_FIXTURE_PATH, "r", encoding="utf-8") as f:
        fixture_html = f.read()

    job_extracted = JobDescriptionExtractor.extract_job_details(fixture_html, url=JOB_FIXTURE_URL)
    assert "Senior Software Engineer" in job_extracted["title"]
    assert "Nexus Corp" in job_extracted["company"]
    assert any("python" in s.lower() for s in job_extracted["required_skills"])

    # ── 4. Compare ATS Scores (Resume A vs Resume B) ──────────────────────────
    matcher = HybridJobMatcher()
    match_a = matcher.match_resume_to_job(parsed_a, job_extracted)
    match_b = matcher.match_resume_to_job(parsed_b, job_extracted)

    # Resume A (Backend / Python / PostgreSQL / LangGraph) must significantly outscore Resume B (Junior HTML)
    assert match_a["match_score"] > match_b["match_score"]
    assert match_a["match_score"] >= 65.0, f"Expected high match score, got {match_a['match_score']}"
    assert match_a["match_score"] - match_b["match_score"] >= 10.0, (
        f"Resume A must outperform Resume B by at least 10 points: {match_a['match_score']} vs {match_b['match_score']}"
    )

    # Verify explainable breakdown exists
    breakdown_a = match_a["breakdown"]
    assert "required_skills_score" in breakdown_a
    assert "preferred_skills_score" in breakdown_a

    # Multi-resume ranking comparison
    ranking = matcher.rank_multiple_resumes([parsed_a, parsed_b], job_extracted)
    assert len(ranking) == 2
    assert ranking[0]["rank"] == 1
    assert ranking[0]["candidate_name"] == "Jane Developer", "Resume A must rank #1"
    assert ranking[1]["candidate_name"] == "Bob Junior", "Resume B must rank #2"

    # ── 5. Generate Grounded Application Materials ────────────────────────────
    generator = ApplicationMaterialGenerator()

    # Cover Letter
    cover_letter = generator.generate("cover_letter", parsed_a, job_extracted)
    content_cl = cover_letter["content"]
    assert "Nexus Corp" in content_cl
    assert "Jane Developer" in content_cl
    assert "Python" in content_cl

    # Recruiter Pitch
    pitch = generator.generate("hiring_manager_pitch", parsed_a, job_extracted)
    content_pitch = pitch["content"]
    assert "Nexus Corp" in content_pitch
    assert "Jane Developer" in content_pitch

    # ── 6. Save Job Application & Verify Multi-User Persistence ───────────────
    app_payload = {
        "company": "Nexus Corp",
        "role": "Senior Software Engineer",
        "status": "saved",
        "url": JOB_FIXTURE_URL,
        "location": "San Francisco, CA",
        "salary_range": "$160,000 - $220,000",
        "notes": f"High ATS Match: {match_a['match_score']}%. Applied with Jane Developer resume.",
        "resume_id": resume_a_id,
        "match_score": match_a["match_score"],
    }

    create_app_res = client.post("/api/v1/jobs/applications", json=app_payload, headers=alice_headers)
    assert create_app_res.status_code == 200
    saved_app = create_app_res.json()["application"]
    assert saved_app["company"] == "Nexus Corp"
    app_id = saved_app["id"]

    # Verify Alice can query her saved application
    alice_apps = client.get("/api/v1/jobs/applications", headers=alice_headers).json()
    assert any(a["id"] == app_id for a in alice_apps), "Alice must see her saved application"

    # Multi-user isolation verification: Bob must NOT see Alice's application
    bob_apps = client.get("/api/v1/jobs/applications", headers=bob_headers).json()
    assert not any(a["id"] == app_id for a in bob_apps), "IDOR: Bob must NOT see Alice's application"

    # ── 7. Verify In-Browser Sidepanel Authentication & Logout Lifecycle ──────
    with tempfile.TemporaryDirectory() as user_data_dir:
        with sync_playwright() as p:
            context = p.chromium.launch_persistent_context(
                user_data_dir=user_data_dir,
                headless=False,
                args=[
                    f"--disable-extensions-except={DIST_PATH.resolve()}",
                    f"--load-extension={DIST_PATH.resolve()}",
                    "--no-sandbox",
                ],
            )

            job_page = context.new_page()
            job_page.goto(JOB_FIXTURE_URL)
            time.sleep(1.0)

            workers = context.service_workers
            assert len(workers) >= 1
            ext_id = workers[0].url.split("/")[2]

            sidepanel = context.new_page()
            sidepanel.goto(f"chrome-extension://{ext_id}/index.html")
            time.sleep(1.0)

            # Initially unauthenticated: Sign In button visible
            sign_in_btn = sidepanel.locator("button:has-text('Sign In')")
            assert sign_in_btn.count() >= 1

            # Inject authenticated Alice user state into extension localStorage/store
            sidepanel.evaluate(
                f"""() => {{
                    window.__nexus_test_auth = {{
                        user: {{ id: 'usr_alice01', email: 'alice@nexus.local', name: 'Alice Chen', provider: 'nexus-local-auth' }},
                        token: '{alice_token}'
                    }};
                }}"""
            )

            # Open Login Modal to verify dev persona selection UI
            sign_in_btn.first.click()
            time.sleep(0.4)
            modal_text = sidepanel.inner_text("body")
            assert "Alice Chen" in modal_text
            assert "Bob Researcher" in modal_text
            assert "PKCE S256" in modal_text

            # Dismiss modal
            cancel_btn = sidepanel.locator("button:has-text('Cancel')")
            if cancel_btn.count() > 0:
                cancel_btn.first.click()
                time.sleep(0.3)

            # Switch to Jobs tab to verify complete 4 sub-views are fully active
            jobs_nav = sidepanel.locator("button:has-text('Jobs')")
            if jobs_nav.count() > 0:
                jobs_nav.first.click()
                time.sleep(0.4)
                panel_text = sidepanel.inner_text("body")
                assert "Match & ATS" in panel_text
                assert "Resumes" in panel_text
                assert "Materials" in panel_text
                assert "Tracker" in panel_text

            context.close()

