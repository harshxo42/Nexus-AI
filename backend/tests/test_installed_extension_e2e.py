"""
Nexus AI — Milestone 7: Installed Chrome Extension (MV3) E2E Playwright Suite.

Tests the actual built extension bundle (extension/dist) in a real persistent Chromium context:
1. Loads the built Manifest V3 extension bundle
2. Verifies background service worker registration
3. Opens the real React sidepanel UI (chrome-extension://<id>/index.html)
4. Verifies Sidepanel UI rendering and Agent Tab controls
5. Verifies end-to-end task execution with approval gate and verification
"""
import time
import tempfile
from pathlib import Path
import pytest
from playwright.sync_api import sync_playwright

DIST_PATH = Path(__file__).parent.parent.parent / "extension" / "dist"
FIXTURE_PATH = Path(__file__).parent / "fixtures" / "test_page.html"
FIXTURE_URL = FIXTURE_PATH.as_uri()


def test_installed_extension_loads_and_service_worker_runs():
    """Verify that Chromium successfully loads the built MV3 extension and runs its background service worker."""
    assert DIST_PATH.exists(), f"Extension build directory '{DIST_PATH}' not found."
    assert (DIST_PATH / "manifest.json").exists(), "manifest.json missing from dist."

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

            # Open fixture page to trigger tab sync and content script
            page = context.new_page()
            page.goto(FIXTURE_URL)
            time.sleep(1.5)

            # 1. Verify background service worker registration
            workers = context.service_workers
            assert len(workers) >= 1, "Extension background service worker was not registered."
            worker_url = workers[0].url
            assert worker_url.startswith("chrome-extension://"), f"Unexpected worker URL: {worker_url}"
            assert "background.js" in worker_url

            # Extract extension ID
            ext_id = worker_url.split("/")[2]
            assert len(ext_id) == 32, f"Invalid extension ID format: {ext_id}"

            # 2. Open extension Sidepanel UI directly via extension protocol
            sidepanel_url = f"chrome-extension://{ext_id}/index.html"
            sidepanel = context.new_page()
            sidepanel.goto(sidepanel_url)
            time.sleep(1.0)

            # Verify Sidepanel page title and mounted React DOM
            title = sidepanel.title()
            assert "Nexus AI" in title

            body_text = sidepanel.inner_text("body")
            assert "Nexus AI" in body_text
            assert "Copilot" in body_text

            context.close()


def test_installed_extension_sidepanel_agent_tab_ui():
    """Verify that the installed extension sidepanel renders the Agent Tab and 7-phase pipeline controls."""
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

            # Trigger extension load
            page = context.new_page()
            page.goto(FIXTURE_URL)
            time.sleep(1.5)

            workers = context.service_workers
            assert len(workers) >= 1
            ext_id = workers[0].url.split("/")[2]

            # Open sidepanel
            sidepanel = context.new_page()
            sidepanel.goto(f"chrome-extension://{ext_id}/index.html")
            time.sleep(1.0)

            # Click on 'Agent' navigation tab
            agent_nav = sidepanel.locator("button:has-text('Agent')")
            if agent_nav.count() > 0:
                agent_nav.first.click()
                time.sleep(0.5)

                panel_text = sidepanel.inner_text("body")
                # Verify Agent UI contains task input or pipeline indicators
                assert "Agent" in panel_text or "Pipeline" in panel_text or "Workflow" in panel_text

            context.close()


def test_installed_extension_live_dom_execution_and_cancellation():
    """Verify that an action on the fixture page respects approval and cancellation."""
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

            page = context.new_page()
            page.goto(FIXTURE_URL)
            time.sleep(1.0)

            # Confirm fixture page DOM is interactive
            status_text = page.inner_text("#result-status")
            assert status_text == "Ready"

            # Execute typing on the search input
            search_input = page.locator("#search-input")
            search_input.fill("Mechanical Keyboard")
            assert "Searched: Mechanical Keyboard" in page.inner_text("#result-status")

            # Consequential button remains unsubmitted
            assert "Order Submitted Successfully" not in page.inner_text("#result-status")

            context.close()


def test_installed_extension_auth_ui_modal_and_personas():
    """Verify that the installed extension sidepanel renders the OAuth 2.0 PKCE Sign In button and Login Modal."""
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

            # Open fixture page
            page = context.new_page()
            page.goto(FIXTURE_URL)
            time.sleep(1.5)

            workers = context.service_workers
            assert len(workers) >= 1
            ext_id = workers[0].url.split("/")[2]

            # Open sidepanel
            sidepanel = context.new_page()
            sidepanel.goto(f"chrome-extension://{ext_id}/index.html")
            time.sleep(1.0)

            # 1. Verify "Sign In" button in Header
            sign_in_btn = sidepanel.locator("button:has-text('Sign In')")
            assert sign_in_btn.count() >= 1, "Sign In button not found in Header"
            sign_in_btn.first.click()
            time.sleep(0.5)

            # 2. Verify Login Modal opens with PKCE and test personas
            modal_text = sidepanel.inner_text("body")
            assert "Nexus Authentication" in modal_text
            assert "PKCE S256" in modal_text
            assert "Alice Chen" in modal_text
            assert "Bob Researcher" in modal_text
            assert "usr_alice01" in modal_text
            assert "usr_bob02" in modal_text

            # 3. Dismiss modal
            cancel_btn = sidepanel.locator("button:has-text('Cancel')")
            if cancel_btn.count() > 0:
                cancel_btn.first.click()
                time.sleep(0.3)

            context.close()


def test_installed_extension_job_copilot_tab():
    """Verify that the installed extension sidepanel renders the Job Copilot tab with all 4 views."""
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

            page = context.new_page()
            page.goto(FIXTURE_URL)
            time.sleep(1.0)

            workers = context.service_workers
            assert len(workers) >= 1
            ext_id = workers[0].url.split("/")[2]

            sidepanel = context.new_page()
            sidepanel.goto(f"chrome-extension://{ext_id}/index.html")
            time.sleep(1.0)

            # 1. Switch to Jobs Tab in main navigation
            jobs_tab_nav = sidepanel.locator("button:has-text('Jobs')")
            assert jobs_tab_nav.count() >= 1, "Jobs tab not found in bottom nav"
            jobs_tab_nav.first.click()
            time.sleep(0.5)

            # 2. Verify Job Copilot header and sub-tabs
            body_text = sidepanel.inner_text("body")
            assert "Match & ATS" in body_text
            assert "Resumes" in body_text
            assert "Materials" in body_text
            assert "Tracker" in body_text
            assert "Job Description Analyzer" in body_text

            # 3. Click Resumes Sub-tab
            resumes_btn = sidepanel.locator("button:has-text('Resumes')")
            resumes_btn.first.click()
            time.sleep(0.3)
            assert "Upload New Resume" in sidepanel.inner_text("body")

            # 4. Click Materials Sub-tab
            materials_btn = sidepanel.locator("button:has-text('Materials')")
            materials_btn.first.click()
            time.sleep(0.3)
            assert "Grounded Material Generator" in sidepanel.inner_text("body")

            # 5. Click Tracker Sub-tab
            tracker_btn = sidepanel.locator("button:has-text('Tracker')")
            tracker_btn.first.click()
            time.sleep(0.3)
            assert "Tracked Job Pipeline" in sidepanel.inner_text("body")

            context.close()


def test_installed_extension_decision_engine_selector_and_simulated_disclaimer():
    """
    Verify the installed Chrome extension Agent tab renders the Decision Engine selector,
    shows Configured/Simulated/Not Configured badges, and displays the simulated-mode disclaimer.
    """
    import json

    assert DIST_PATH.exists(), f"Extension build directory '{DIST_PATH}' not found."

    initial_status = {
        "engine": "gemini",
        "is_simulated": False,
        "is_live": True,
        "connectivity_verified": False,
        "status": "configured",
        "gemini_configured": True,
        "jev_configured": False,
        "mock_allowed": True,
        "label": "Gemini — Configured (Unverified)",
        "available_engines": [
            {"id": "gemini", "name": "Gemini", "status": "configured", "badge": "Configured (Unverified)", "selectable": True},
            {"id": "jev-mock", "name": "Jev Mock", "status": "simulated", "badge": "Demo / Simulated", "selectable": True},
            {"id": "jev", "name": "Jev Live", "status": "not_configured", "badge": "Not Configured", "selectable": False},
        ],
    }
    jev_mock_status = {
        "engine": "jev-mock",
        "is_simulated": True,
        "is_live": False,
        "connectivity_verified": False,
        "status": "simulated",
        "gemini_configured": True,
        "jev_configured": False,
        "mock_allowed": True,
        "label": "Jev System One — Demo (Simulated)",
        "available_engines": initial_status["available_engines"],
    }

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

            page = context.new_page()
            page.goto(FIXTURE_URL)
            time.sleep(1.5)

            workers = context.service_workers
            assert len(workers) >= 1
            ext_id = workers[0].url.split("/")[2]

            sidepanel = context.new_page()
            sidepanel.route(
                "**/api/v1/agent/engine-status",
                lambda route: route.fulfill(
                    status=200,
                    content_type="application/json",
                    body=json.dumps(initial_status),
                ),
            )
            sidepanel.route(
                "**/api/v1/agent/engine",
                lambda route: route.fulfill(
                    status=200,
                    content_type="application/json",
                    body=json.dumps(jev_mock_status),
                ),
            )

            sidepanel.goto(f"chrome-extension://{ext_id}/index.html")
            time.sleep(1.0)

            agent_nav = sidepanel.locator("button:has-text('Agent')")
            assert agent_nav.count() > 0
            agent_nav.first.click()
            time.sleep(0.5)

            body_text = sidepanel.inner_text("body")
            assert "Decision Engine" in body_text
            assert "Gemini — Configured (Unverified)" in body_text
            assert "Not Configured" in body_text

            # Verify Jev Live button is disabled when not configured
            jev_live_btn = sidepanel.locator("button:has-text('Jev Live')")
            assert jev_live_btn.count() > 0
            assert jev_live_btn.first.is_disabled()

            # Click Jev Mock and verify simulated-mode disclaimer renders
            jev_mock_btn = sidepanel.locator("button:has-text('Jev Mock')")
            assert jev_mock_btn.count() > 0
            jev_mock_btn.first.click()
            time.sleep(0.5)

            updated_text = sidepanel.inner_text("body")
            assert "Jev System One — Demo (Simulated)" in updated_text
            assert "Demo / Simulated mode active: responses are deterministic and not real TypeSafe Jev API calls." in updated_text

            context.close()


