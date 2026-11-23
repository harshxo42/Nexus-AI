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
