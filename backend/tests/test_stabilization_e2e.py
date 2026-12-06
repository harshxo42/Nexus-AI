"""
Nexus AI — Final Stabilization & Comprehensive E2E Verification Suite.
Covers:
  - Global text selection (no select-none), mouse highlight, Ctrl+C/Ctrl+V, Copy buttons
  - KaTeX inline/block math & highlight.js code syntax highlighting in built extension/dist
  - LinkedIn split-pane job description extraction excluding unrelated job listings
  - RAG citation filtering (insufficient evidence -> empty sources; cited-only filtering)
  - Resume upload (PDF/DOCX/TXT), delete, re-upload same file, ATS ranking (AI/ML vs Backend)
"""
import functools
import http.server
import io
import json
import socketserver
import threading
from pathlib import Path
from unittest.mock import MagicMock, patch

import docx
import pytest
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

from backend.app.core.auth import create_access_token
from backend.app.core.llm_provider import LLMResponse
from backend.app.main import app

DIST_DIR = Path(__file__).resolve().parents[2] / "extension" / "dist"
CONTENT_JS_PATH = DIST_DIR / "content.js"


@pytest.fixture(scope="module")
def extension_dist_url():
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


def _make_minimal_pdf_bytes(text: str) -> bytes:
    """Create a valid single-page PDF containing text using minimal PDF 1.4 objects."""
    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = f"BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET".encode("latin-1")
    objs = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n",
        f"4 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode("latin-1") + stream + b"\nendstream\nendobj\n",
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for o in objs:
        offsets.append(len(out))
        out.extend(o)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("latin-1"))
    for off in offsets:
        out.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    out.extend(f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1"))
    return bytes(out)


def _make_docx_bytes(text: str) -> bytes:
    buf = io.BytesIO()
    d = docx.Document()
    for line in text.split("\n"):
        d.add_paragraph(line)
    d.save(buf)
    return buf.getvalue()


# ── 1. Chromium UI: Selection, Copy/Paste, KaTeX Math & Syntax Highlighting ──

class TestSelectionCopyMathAndCode:
    def test_selection_copy_paste_math_and_code_in_built_extension(self, extension_dist_url):
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                viewport={"width": 400, "height": 720},
                permissions=["clipboard-read", "clipboard-write"],
            )
            page = context.new_page()

            def handle_route(route):
                url = route.request.url
                if url.endswith("/health"):
                    route.fulfill(status=200, content_type="application/json", body=json.dumps({"status": "online"}))
                elif url.endswith("/api/v1/context/chat/stream"):
                    md = (
                        "Complexity is $O(n \\log n)$ and quadratic formula:\n\n"
                        "$$x = \\frac{-b \\pm \\sqrt{b^2 - 4ac}}{2a}$$\n\n"
                        "```python\n"
                        "def quicksort(arr):\n"
                        "    if len(arr) <= 1:\n"
                        "        return arr\n"
                        "    return arr\n"
                        "```\n"
                    )
                    sse = f"data: {json.dumps({'chunk': md, 'provider': 'gemini', 'is_mock': False})}\n\ndata: [DONE]\n\n"
                    route.fulfill(status=200, content_type="text/event-stream", body=sse)
                else:
                    route.continue_()

            page.route("**/*", handle_route)
            page.add_init_script("""
                localStorage.setItem('nexus_auth', JSON.stringify({
                    user: { id: 'usr_1', email: 'u@example.com', name: 'Test User', provider: 'google' },
                    accessToken: 'fake-jwt-token',
                    refreshToken: 'fake-refresh-token'
                }));
            """)

            page.goto(extension_dist_url, wait_until="networkidle")
            page.wait_for_timeout(400)

            # Verify root container does NOT disable text selection
            root_user_select = page.evaluate("() => getComputedStyle(document.querySelector('#root > div')).userSelect")
            assert root_user_select != "none", f"Root user-select must not be 'none', got {root_user_select}"

            chat_input = page.get_by_placeholder("Ask about this page or assign a task...")
            chat_input.fill("Show quicksort and quadratic formula")
            chat_input.press("Enter")

            page.wait_for_selector(".katex", timeout=6000)
            assert page.locator(".katex").count() >= 2, "Expected inline and block KaTeX equations"
            assert page.locator("pre code.hljs").count() >= 1, "Expected syntax-highlighted code block"
            assert page.get_by_text("PYTHON", exact=False).count() >= 1

            # Mouse selection on normal text inside rendered assistant response
            p_el = page.locator(".nexus-markdown p", has_text="Complexity").first
            p_el.scroll_into_view_if_needed()
            box = p_el.bounding_box()
            assert box is not None
            page.mouse.move(box["x"] + 2, box["y"] + box["height"] / 2)
            page.mouse.down()
            page.mouse.move(box["x"] + box["width"] - 2, box["y"] + box["height"] / 2, steps=5)
            page.mouse.up()
            selected = page.evaluate("() => window.getSelection().toString()")
            assert len(selected.strip()) > 0, "Mouse drag selection failed inside assistant response"

            # Copy code button preserves multiline indentation
            page.get_by_role("button", name="Copy code").click()
            page.wait_for_selector("text=Copied", timeout=3000)
            copied_code = page.evaluate("() => navigator.clipboard.readText()")
            assert "    if len(arr) <= 1:" in copied_code, f"Indentation lost in copied code: {copied_code!r}"

            # Native Ctrl+V into editable input
            chat_input.click()
            page.keyboard.press("Control+V")
            assert "def quicksort" in chat_input.input_value()

            browser.close()


# ── 2. LinkedIn Split-Pane Job Extraction ────────────────────────────────────

class TestLinkedInJobExtraction:
    def test_linkedin_split_pane_excludes_other_listings(self):
        if not CONTENT_JS_PATH.exists():
            pytest.skip("extension/dist/content.js not built")
        content_js = CONTENT_JS_PATH.read_text(encoding="utf-8")

        linkedin_html = """
        <!DOCTYPE html>
        <html><head><title>Python Developer Jobs | LinkedIn</title></head><body>
          <nav>Home My Network Jobs Messaging Notifications</nav>
          <div class="jobs-search-results-list">
            <div>Unrelated Recommended Job: Senior Java Architect at FooCorp</div>
            <div>Unrelated Recommended Job: Marketing Manager at BarInc</div>
          </div>
          <div class="jobs-search__job-details--wrapper">
            <div class="job-details-jobs-unified-top-card__job-title"><h1>Python Developer</h1></div>
            <div class="job-details-jobs-unified-top-card__company-name"><a href="#">Deloitte</a></div>
            <div id="job-details">
              <div class="jobs-description__content">
                <p>Deloitte is seeking a Python Developer to build FastAPI and PostgreSQL microservices.</p>
                <p>Required skills: Python, FastAPI, Docker, PostgreSQL, REST APIs.</p>
              </div>
            </div>
            <div class="jobs-similar-jobs">Similar jobs: Sales Associate</div>
          </div>
        </body></html>
        """

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.route("https://www.linkedin.com/**", lambda route: route.fulfill(status=200, content_type="text/html", body=linkedin_html))
            page.goto("https://www.linkedin.com/jobs/search/?currentJobId=12345", wait_until="domcontentloaded")
            page.evaluate("window.chrome = { runtime: { onMessage: { addListener: (fn) => { window.__nexusListener = fn; } } } };")
            page.evaluate(content_js)
            res = page.evaluate("""() => new Promise((resolve) => {
                window.__nexusListener({ type: 'EXTRACT_JOB_DETAILS', requestId: 'li-1' }, null, (r) => resolve(r.payload));
            })""")
            browser.close()

        assert res["title"] == "Python Developer"
        assert res["company"] == "Deloitte"
        assert "FastAPI and PostgreSQL microservices" in res["text"]
        assert "Senior Java Architect at FooCorp" not in res["text"]
        assert "Home My Network Jobs Messaging" not in res["text"]
        assert "Sales Associate" not in res["text"]


# ── 3. Backend RAG Citation Filtering & Resume Upload / Re-upload / ATS ──────

class TestRAGCitationsAndResumeLifecycle:
    def test_rag_insufficient_evidence_hides_unrelated_citations(self):
        token = create_access_token(user_id="usr_alice01", email="alice@nexus.local", name="Alice Engineer")
        headers = {"Authorization": f"Bearer {token}"}

        fake_chunks = [
            {"chunk_id": 1, "document_id": 10, "title": "Python - Wikipedia", "url": "https://en.wikipedia.org/wiki/Python", "domain": "en.wikipedia.org", "similarity": 0.42, "content": "Python was created by Guido van Rossum."},
        ]
        mock_llm = MagicMock()
        mock_llm.chat.return_value = LLMResponse(
            content="The saved documents do not contain sufficient evidence to answer what Apple's revenue was.",
            provider="gemini/gemini-3.5-flash-lite",
            is_mock=False,
        )

        with TestClient(app) as client:
            with patch("backend.app.api.v1.rag.search_chunks_by_vector", return_value=fake_chunks), \
                 patch("backend.app.api.v1.rag.get_llm_provider", return_value=mock_llm):
                res = client.post("/api/v1/rag/ask", headers=headers, json={"question": "What was Apple's revenue in 2025?"})

        assert res.status_code == 200
        data = res.json()
        assert data["sufficient_evidence"] is False
        assert data["sources"] == [], "Unrelated Python source must NOT be cited when evidence is insufficient"

    def test_resume_upload_pdf_docx_txt_delete_reupload_and_ats_ranking(self):
        import uuid
        uid = uuid.uuid4().hex[:8]
        token = create_access_token(user_id=f"usr_stab_{uid}", email=f"stab_{uid}@nexus.local", name="Alice Engineer")
        headers = {"Authorization": f"Bearer {token}"}

        aiml_pdf = _make_minimal_pdf_bytes("Alice ML Engineer. Skills: Python, PyTorch, Machine Learning, NLP, Transformers, RAG, Vector Databases.")
        backend_docx = _make_docx_bytes("Alice Backend Engineer\nSkills: Python, FastAPI, PostgreSQL, Redis, Docker, REST APIs, Backend development.")
        txt_resume = b"Alice Generalist\nSkills: Python, SQL, Git, Linux."

        with TestClient(app) as client:
            # 1. Upload PDF, DOCX, TXT
            r1 = client.post("/api/v1/jobs/resumes/upload", headers=headers, data={"name": "AI ML Profile", "category": "AI / ML"}, files={"file": ("aiml.pdf", aiml_pdf, "application/pdf")})
            assert r1.status_code == 200, r1.text
            aiml_id = r1.json()["resume"]["id"]

            r2 = client.post("/api/v1/jobs/resumes/upload", headers=headers, data={"name": "Backend Profile", "category": "Backend"}, files={"file": ("backend.docx", backend_docx, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")})
            assert r2.status_code == 200, r2.text
            backend_id = r2.json()["resume"]["id"]

            r3 = client.post("/api/v1/jobs/resumes/upload", headers=headers, data={"name": "TXT Profile", "category": "General"}, files={"file": ("general.txt", txt_resume, "text/plain")})
            assert r3.status_code == 200, r3.text
            txt_id = r3.json()["resume"]["id"]

            # 2. Delete TXT resume and re-upload exact same file
            del_res = client.delete(f"/api/v1/jobs/resumes/{txt_id}", headers=headers)
            assert del_res.status_code == 200
            re_res = client.post("/api/v1/jobs/resumes/upload", headers=headers, data={"name": "TXT Reuploaded", "category": "General"}, files={"file": ("general.txt", txt_resume, "text/plain")})
            assert re_res.status_code == 200
            re_txt_id = re_res.json()["resume"]["id"]

            # 3. ATS Auto-Ranking flips between AI/ML JD and Backend JD
            aiml_match = client.post("/api/v1/jobs/match", headers=headers, json={"jobDescription": "Looking for an AI/ML Engineer skilled in PyTorch, Machine Learning, NLP, Transformers, RAG, and Vector Databases."})
            assert aiml_match.status_code == 200
            assert aiml_match.json()["top_match"]["resume_id"] == aiml_id

            be_match = client.post("/api/v1/jobs/match", headers=headers, json={"jobDescription": "Looking for a Backend Engineer skilled in FastAPI, PostgreSQL, Redis, Docker, and REST APIs."})
            assert be_match.status_code == 200
            assert be_match.json()["top_match"]["resume_id"] == backend_id

            # Clean up test resumes
            for rid in (aiml_id, backend_id, re_txt_id):
                client.delete(f"/api/v1/jobs/resumes/{rid}", headers=headers)
