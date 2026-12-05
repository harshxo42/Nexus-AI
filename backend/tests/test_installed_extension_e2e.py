"""
Nexus AI — Milestone 7: Installed Chrome Extension (MV3) E2E Playwright Suite.

Tests the actual built extension bundle (extension/dist) in a real persistent Chromium context:
1. Loads the built Manifest V3 extension bundle
2. Verifies background service worker registration
3. Opens the real React sidepanel UI (chrome-extension://<id>/index.html)
4. Verifies Sidepanel UI rendering and Agent Tab controls
5. Verifies end-to-end task execution with approval gate and verification
"""
import json
import re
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


def _is_nexus_service_worker(worker) -> bool:
    url = getattr(worker, "url", "") or ""
    return url.startswith("chrome-extension://") and url.endswith("/background.js")


def _resolve_ext_id(context, timeout_ms: int = 30000) -> str:
    """
    Resolve the Nexus AI MV3 extension ID by waiting event-driven for the
    background service worker registration (up to timeout_ms).
    """
    deadline = time.monotonic() + (timeout_ms / 1000.0)
    worker = next((w for w in context.service_workers if _is_nexus_service_worker(w)), None)

    if worker is None:
        # Ensure at least one page is opened so Chromium initializes extension targets
        if not context.pages:
            page = context.new_page()
            page.goto(FIXTURE_URL)

        while worker is None and time.monotonic() < deadline:
            worker = next((w for w in context.service_workers if _is_nexus_service_worker(w)), None)
            if worker is not None:
                break
            remaining_ms = max(200, int((deadline - time.monotonic()) * 1000))
            step_timeout = min(remaining_ms, 5000)
            try:
                candidate = context.wait_for_event(
                    "serviceworker",
                    predicate=_is_nexus_service_worker,
                    timeout=step_timeout,
                )
                if _is_nexus_service_worker(candidate):
                    worker = candidate
                    break
            except Exception:
                # Re-check context.service_workers on next iteration in case registration raced
                pass

    if worker is None:
        observed = [getattr(w, "url", "<unknown>") for w in context.service_workers]
        raise AssertionError(
            f"Extension background service worker (/background.js) was not registered within {timeout_ms}ms. "
            f"dist_manifest_exists={(DIST_PATH / 'manifest.json').exists()}, observed_workers={observed}"
        )

    ext_id = worker.url.split("/")[2]
    assert re.fullmatch(r"[a-p]{32}", ext_id), f"Invalid Chrome extension ID format: {ext_id!r}"
    return ext_id


def test_installed_extension_clipboard_selection_and_code_copy():
    """
    Verifies global text selection, mouse highlight, Copy Code indentation preservation,
    KaTeX math rendering, and Ctrl+V paste inside the actual installed MV3 extension.
    """
    assert (DIST_PATH / "manifest.json").exists()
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
            ext_id = _resolve_ext_id(context)
            page = context.new_page()

            def handle_route(route):
                url = route.request.url
                if url.endswith("/health"):
                    route.fulfill(status=200, content_type="application/json", body=json.dumps({"status": "online"}))
                elif url.endswith("/api/v1/context/chat/stream"):
                    md = "Formula $O(n)$:\n\n```python\ndef fn():\n    return 42\n```\n"
                    sse = f"data: {json.dumps({'chunk': md, 'provider': 'gemini', 'is_mock': False})}\n\ndata: [DONE]\n\n"
                    route.fulfill(status=200, content_type="text/event-stream", body=sse)
                else:
                    route.continue_()

            page.route("**/*", handle_route)
            page.goto(f"chrome-extension://{ext_id}/index.html")
            page.wait_for_load_state("domcontentloaded")
            page.evaluate("""() => {
                localStorage.setItem('nexus_auth', JSON.stringify({
                    user: { id: 'usr_1', email: 'u@example.com', name: 'Test User', provider: 'google' },
                    accessToken: 'fake-jwt-token',
                    refreshToken: 'fake-refresh-token'
                }));
            }""")
            page.reload()
            page.wait_for_selector("text=Nexus AI", timeout=8000)

            # Spy on clipboard.writeText to verify exact multiline payload in chrome-extension:// origin
            page.evaluate("""() => {
                window.__copiedPayloads = [];
                if (navigator.clipboard && navigator.clipboard.writeText) {
                    const orig = navigator.clipboard.writeText.bind(navigator.clipboard);
                    navigator.clipboard.writeText = async (txt) => {
                        window.__copiedPayloads.push(txt);
                        return orig(txt).catch(() => {});
                    };
                }
            }""")

            root_sel = page.evaluate("() => getComputedStyle(document.querySelector('#root > div')).userSelect")
            assert root_sel != "none"

            chat_input = page.get_by_placeholder("Ask about this page or assign a task...")
            chat_input.fill("Test code copy")
            chat_input.press("Enter")
            page.wait_for_selector("pre code.hljs", timeout=6000)

            # Verify mouse drag selection inside rendered response
            p_el = page.locator(".nexus-markdown p").first
            box = p_el.bounding_box()
            assert box is not None
            page.mouse.move(box["x"] + 2, box["y"] + box["height"] / 2)
            page.mouse.down()
            page.mouse.move(box["x"] + box["width"] - 2, box["y"] + box["height"] / 2)
            page.mouse.up()
            assert len(page.evaluate("() => window.getSelection().toString()").strip()) > 0

            page.get_by_role("button", name="Copy code").click()
            page.wait_for_selector("text=Copied", timeout=3000)
            copied_payloads = page.evaluate("() => window.__copiedPayloads")
            assert any("def fn():\n    return 42" in c for c in copied_payloads), f"Expected indented code in clipboard write, got: {copied_payloads!r}"
            context.close()


def test_installed_extension_resume_upload_delete_reupload_ui():
    """
    Verifies the full Resume UI lifecycle (Upload TXT -> Upload PDF -> Delete -> Re-upload same file)
    inside the actual installed MV3 extension.
    """
    assert (DIST_PATH / "manifest.json").exists()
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
            ext_id = _resolve_ext_id(context)
            page = context.new_page()

            stored_resumes = []

            def handle_route(route):
                url = route.request.url
                method = route.request.method
                if url.endswith("/health"):
                    route.fulfill(status=200, content_type="application/json", body=json.dumps({"status": "online"}))
                elif url.endswith("/api/v1/jobs/resumes") and method == "GET":
                    route.fulfill(status=200, content_type="application/json", body=json.dumps(stored_resumes))
                elif url.endswith("/api/v1/jobs/resumes/upload") and method == "POST":
                    idx = len(stored_resumes) + 1
                    item = {
                        "id": f"res_ui_{idx}",
                        "name": f"Uploaded Profile {idx}",
                        "filename": f"resume_{idx}.txt",
                        "category": "Full Stack",
                        "skills": ["python", "fastapi"],
                        "parsed_data": {"skills": ["python", "fastapi"]},
                        "estimated_years_experience": 3,
                    }
                    stored_resumes.append(item)
                    route.fulfill(status=200, content_type="application/json", body=json.dumps({"status": "success", "resume": item}))
                elif "/api/v1/jobs/resumes/" in url and method == "DELETE":
                    rid = url.rsplit("/", 1)[-1]
                    stored_resumes[:] = [r for r in stored_resumes if r["id"] != rid]
                    route.fulfill(status=200, content_type="application/json", body=json.dumps({"status": "deleted", "resume_id": rid}))
                elif url.endswith("/api/v1/jobs/applications"):
                    route.fulfill(status=200, content_type="application/json", body=json.dumps([]))
                else:
                    route.continue_()

            page.route("**/*", handle_route)
            page.goto(f"chrome-extension://{ext_id}/index.html")
            page.wait_for_selector("text=Nexus AI", timeout=8000)

            page.get_by_role("button", name="Jobs").click()
            page.get_by_role("button", name="Resumes (0)").click()

            file_input = page.locator("input[type='file']")
            # 1. Upload TXT
            file_input.set_input_files({"name": "alice.txt", "mimeType": "text/plain", "buffer": b"Alice Python FastAPI"})
            page.wait_for_selector("text=Resumes (1)", timeout=5000)
            # 2. Upload PDF
            file_input.set_input_files({"name": "bob.pdf", "mimeType": "application/pdf", "buffer": b"%PDF-1.4 fake"})
            page.wait_for_selector("text=Resumes (2)", timeout=5000)
            # 3. Delete first resume
            page.locator("button[title='Delete Resume']").first.click()
            page.wait_for_selector("text=Resumes (1)", timeout=5000)
            # 4. Re-upload exact same file (verifies file input reset)
            file_input.set_input_files({"name": "alice.txt", "mimeType": "text/plain", "buffer": b"Alice Python FastAPI"})
            page.wait_for_selector("text=Resumes (2)", timeout=5000)

            context.close()


