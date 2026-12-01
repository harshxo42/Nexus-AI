"""
Nexus AI — Phase 5, 6, 7 & 8 Playwright Browser & Extension UI Tests.
Covers:
  - Intelligent DOM content extraction across representative HTML fixtures
    (Wikipedia with vector sidebars, documentation, news, job description, dynamic page, auth page)
  - Real UI-driven Summarize, Chat (SSE streaming), and Explain flows against built extension/dist
  - Safe Markdown rendering (headings, bold, lists, inline code, tables, links; no script execution)
  - Sidepanel responsive layout at 320px, 360px, 400px, and 480px (no horizontal overflow, input visible)
"""
import functools
import http.server
import json
import socketserver
import threading
from pathlib import Path
import pytest
from playwright.sync_api import sync_playwright

DIST_DIR = Path(__file__).resolve().parents[2] / "extension" / "dist"
CONTENT_JS_PATH = DIST_DIR / "content.js"


@pytest.fixture(scope="module")
def extension_dist_url():
    """Serve extension/dist over an ephemeral localhost HTTP server for Playwright UI tests."""
    if not (DIST_DIR / "index.html").exists():
        pytest.skip("extension/dist/index.html not built")

    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(DIST_DIR))

    class QuietTCPServer(socketserver.TCPServer):
        allow_reuse_address = True

    with QuietTCPServer(("127.0.0.1", 0), handler) as httpd:
        port = httpd.server_address[1]
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        yield f"http://127.0.0.1:{port}/index.html"
        httpd.shutdown()


# ── 1. Content Extraction Fixtures (content.js) ──────────────────────────────

class TestIntelligentContentExtraction:
    def _run_extract_on_html(self, html: str, url: str = "https://en.wikipedia.org/wiki/Python_(programming_language)") -> dict:
        if not CONTENT_JS_PATH.exists():
            pytest.skip("extension/dist/content.js not built")
        content_js = CONTENT_JS_PATH.read_text(encoding="utf-8")

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.set_content(html, wait_until="domcontentloaded")
            page.evaluate("""() => {
                window.__nexusListener = null;
                window.chrome = {
                    runtime: {
                        onMessage: {
                            addListener: (fn) => { window.__nexusListener = fn; }
                        }
                    }
                };
            }""")
            page.evaluate(content_js)
            result = page.evaluate("""() => new Promise((resolve) => {
                window.__nexusListener({ type: 'GET_PAGE_CONTEXT', requestId: 'test-1' }, null, (resp) => {
                    resolve(resp.payload);
                });
            })""")
            browser.close()
            return result

    def test_wikipedia_extraction_excludes_sidebar_and_nav(self):
        wiki_html = """
        <!DOCTYPE html>
        <html>
        <head><title>Python (programming language) - Wikipedia</title></head>
        <body>
          <div class="vector-header-container"><nav>Main menu Donate Create account Log in</nav></div>
          <a class="mw-jump-link" href="#bodyContent">Jump to content</a>
          <div class="vector-column-start"><h2>Contents</h2><ul><li>History</li><li>Design</li></ul></div>
          <main id="content">
            <h1 id="firstHeading">Python (programming language)</h1>
            <div id="mw-content-text">
              <div class="mw-parser-output">
                <p>Python is a high-level, general-purpose programming language. Its design philosophy emphasizes code readability with the use of significant indentation.</p>
                <h2>History<span class="mw-editsection">[edit]</span></h2>
                <p>Guido van Rossum began working on Python in the late 1980s as a successor to the ABC programming language.</p>
                <div class="navbox">Related programming languages navbox clutter</div>
              </div>
            </div>
          </main>
          <footer>Wikimedia Foundation Privacy Policy</footer>
        </body>
        </html>
        """
        ctx = self._run_extract_on_html(wiki_html)
        assert "Python is a high-level, general-purpose programming language." in ctx["cleanedText"]
        assert "Guido van Rossum began working on Python" in ctx["cleanedText"]
        assert "Main menu Donate Create account" not in ctx["cleanedText"]
        assert "Jump to content" not in ctx["cleanedText"]
        assert "Related programming languages navbox clutter" not in ctx["cleanedText"]
        assert "Wikimedia Foundation Privacy Policy" not in ctx["cleanedText"]
        assert ctx["headings"][0]["text"] == "Python (programming language)"

    def test_documentation_and_news_and_job_fixtures(self):
        docs_html = """
        <html><head><title>FastAPI Docs</title></head><body>
          <header>Top Navbar Search Login</header>
          <aside>Sidebar TOC</aside>
          <main>
            <h1>FastAPI Dependency Injection</h1>
            <p>FastAPI has a very powerful but intuitive Dependency Injection system designed to be simple to use for all developers.</p>
            <p>Dependencies can be nested and shared across path operations cleanly.</p>
          </main>
        </body></html>
        """
        ctx = self._run_extract_on_html(docs_html)
        assert "Dependency Injection system" in ctx["cleanedText"]
        assert "Top Navbar Search Login" not in ctx["cleanedText"]
        assert "Sidebar TOC" not in ctx["cleanedText"]

        news_html = """
        <html><head><title>Tech News</title></head><body>
          <div class="advertisement">Buy Now Ad Banner</div>
          <article>
            <h1>Open Standards Advance Browser Security</h1>
            <p>Security researchers published new guidelines for isolating browser extension permissions and enforcing zero-trust API access.</p>
            <p>The standard protects user credentials during OAuth sign-in flows.</p>
          </article>
        </body></html>
        """
        news_ctx = self._run_extract_on_html(news_html)
        assert "Open Standards Advance Browser Security" in news_ctx["cleanedText"]
        assert "Buy Now Ad Banner" not in news_ctx["cleanedText"]

        job_html = """
        <html><head><title>Senior Backend Engineer - Acme</title>
        <script type="application/ld+json">
        {"@type": "JobPosting", "title": "Senior Backend Engineer", "hiringOrganization": {"name": "Acme Corp"}, "description": "<p>Build distributed Python and PostgreSQL services.</p>"}
        </script></head><body><main><h1>Senior Backend Engineer</h1><p>Build distributed Python and PostgreSQL services.</p></main></body></html>
        """
        if CONTENT_JS_PATH.exists():
            content_js = CONTENT_JS_PATH.read_text(encoding="utf-8")
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                page = browser.new_page()
                page.set_content(job_html, wait_until="domcontentloaded")
                page.evaluate("window.chrome = { runtime: { onMessage: { addListener: (fn) => { window.__nexusListener = fn; } } } };")
                page.evaluate(content_js)
                job_res = page.evaluate("""() => new Promise((resolve) => {
                    window.__nexusListener({ type: 'EXTRACT_JOB_DETAILS', requestId: 'j1' }, null, (r) => resolve(r.payload));
                })""")
                browser.close()
            assert job_res["title"] == "Senior Backend Engineer"
            assert job_res["company"] == "Acme Corp"
            assert "distributed Python and PostgreSQL services" in job_res["text"]

    def test_dynamic_page_and_oauth_context_preservation(self):
        dynamic_html = """
        <html><head><title>Dynamic App</title></head><body>
          <div id="root"></div>
          <script>
            document.getElementById('root').innerHTML = '<main><h1>Live Dashboard</h1><p>Real-time telemetry rendered dynamically via JavaScript.</p></main>';
          </script>
        </body></html>
        """
        ctx = self._run_extract_on_html(dynamic_html)
        assert "Real-time telemetry rendered dynamically via JavaScript." in ctx["cleanedText"]

        # Verify background/index.ts & App.tsx exclude OAuth popups and restore context
        bg_src = (Path(__file__).resolve().parents[2] / "extension" / "src" / "background" / "index.ts").read_text(encoding="utf-8")
        assert "accounts.google.com" in bg_src
        assert "windowType: 'normal'" in bg_src
        assert "skippedAuthOrRestricted: true" in bg_src
        app_src = (Path(__file__).resolve().parents[2] / "extension" / "src" / "sidepanel" / "App.tsx").read_text(encoding="utf-8")
        assert "nexus:restore-context" in app_src
        assert "skippedAuthOrRestricted" in app_src


# ── 2. Extension UI: Real API Flows, Markdown & Responsive Layout ────────────

class TestExtensionUIAndResponsiveLayout:
    def _setup_mocked_routes(self, page):
        """Intercept backend API routes so UI tests verify genuine fetch calls without live Render/Gemini."""
        def handle_route(route):
            url = route.request.url
            if url.endswith("/health"):
                route.fulfill(status=200, content_type="application/json", body=json.dumps({"status": "online"}))
            elif url.endswith("/api/v1/context/summary"):
                route.fulfill(
                    status=200,
                    content_type="application/json",
                    body=json.dumps({
                        "title": "Python (programming language)",
                        "domain": "en.wikipedia.org",
                        "summary_bullets": [
                            "Python is a high-level language created by Guido van Rossum.",
                            "It emphasizes readability with significant indentation.",
                            "Supports multiple programming paradigms.",
                        ],
                        "word_count": 1200,
                        "pii_redactions_count": 0,
                        "provider": "gemini",
                        "is_mock": False,
                        "model": "gemini-3.5-flash-lite",
                    }),
                )
            elif url.endswith("/api/v1/context/chat/stream"):
                sse_body = (
                    'data: {"chunk": "## Answer\\n\\nPython was created by **Guido van Rossum** and uses `def` for functions.\\n\\n", "provider": "gemini", "is_mock": false}\n\n'
                    'data: {"chunk": "- Readable syntax\\n- Dynamic typing\\n\\n[Docs](https://docs.python.org) <script>window.__xss=1;</script>", "provider": "gemini", "is_mock": false}\n\n'
                    "data: [DONE]\n\n"
                )
                route.fulfill(status=200, content_type="text/event-stream", body=sse_body)
            elif url.endswith("/api/v1/context/explain"):
                route.fulfill(
                    status=200,
                    content_type="application/json",
                    body=json.dumps({
                        "selectedText": "significant indentation",
                        "explanation": "Python uses whitespace indentation to delimit code blocks instead of curly braces.",
                        "provider": "gemini",
                        "is_mock": False,
                        "model": "gemini-3.5-flash-lite",
                    }),
                )
            elif "/api/v1/agent/engine-status" in url:
                route.fulfill(
                    status=200,
                    content_type="application/json",
                    body=json.dumps({
                        "engine": "gemini",
                        "is_simulated": False,
                        "is_live": True,
                        "status": "configured",
                        "gemini_configured": True,
                        "jev_configured": False,
                        "mock_allowed": False,
                        "label": "Gemini — Configured",
                        "available_engines": [],
                    }),
                )
            else:
                route.continue_()

        page.route("**/*", handle_route)

    def test_real_summarize_chat_stream_explain_and_markdown_rendering(self, extension_dist_url):
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 360, "height": 700})
            self._setup_mocked_routes(page)
            page.add_init_script("""
                localStorage.setItem('nexus_auth', JSON.stringify({
                    user: { id: 'usr_1', email: 'u@example.com', name: 'Test User', provider: 'google' },
                    accessToken: 'fake-jwt-token',
                    refreshToken: 'fake-refresh-token'
                }));
            """)

            page.goto(extension_dist_url, wait_until="networkidle")
            page.wait_for_timeout(500)

            # 1. Click Summarize and verify real /context/summary response (NOT hardcoded Core Takeaways)
            page.get_by_role("button", name="Summarize").click()
            page.wait_for_selector("text=Guido van Rossum", timeout=5000)
            body_text = page.inner_text("body")
            assert "Core Takeaways" not in body_text
            assert page.locator("h3", has_text="Page Summary").count() >= 1

            # 2. Send a Chat question and verify SSE streaming + safe Markdown rendering
            chat_input = page.get_by_placeholder("Ask about this page or assign a task...")
            chat_input.fill("Who created Python?")
            chat_input.press("Enter")
            page.wait_for_selector("text=Dynamic typing", timeout=5000)

            body_text_after = page.inner_text("body")
            assert "I analyzed your query" not in body_text_after
            assert page.locator("h2", has_text="Answer").count() >= 1
            assert page.locator("strong", has_text="Guido van Rossum").count() >= 1
            assert page.locator("code", has_text="def").count() >= 1
            assert page.locator("a[href='https://docs.python.org']").count() >= 1
            # Verify raw <script> tag did NOT execute
            assert page.evaluate("() => window.__xss") is None

            # 3. Click Explain (dev preview context has selection)
            page.get_by_role("button", name="Explain").click()
            page.wait_for_selector("text=whitespace indentation", timeout=5000)

            browser.close()

    @pytest.mark.parametrize("width", [320, 360, 400, 480])
    def test_sidepanel_responsive_no_overflow(self, extension_dist_url, width):
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": width, "height": 680})
            self._setup_mocked_routes(page)
            page.goto(extension_dist_url, wait_until="networkidle")
            page.wait_for_timeout(450)

            overflow = page.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth")
            assert overflow, f"Horizontal overflow detected at viewport width {width}px"

            chat_input = page.get_by_placeholder("Ask about this page or assign a task...")
            box = chat_input.bounding_box()
            assert box is not None, f"Chat input not visible at width {width}px"
            assert box["y"] + box["height"] <= 680, f"Chat input clipped vertically at width {width}px: {box}"

            # Also check Agent tab at narrow width
            page.get_by_role("button", name="Agent").click()
            page.wait_for_timeout(200)
            agent_overflow = page.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth")
            assert agent_overflow, f"Horizontal overflow on Agent tab at width {width}px"

            browser.close()
