"""
Nexus AI — Multi-User Isolation & Anti-Tampering Test Suite

Verifies:
1. Strict data isolation between Alice and Bob.
2. RAG document isolation.
3. RAG deletion IDOR prevention.
4. RAG vector search isolation.
5. Agent session isolation.
6. Agent approval gate protection.
7. Agent verification hijacking prevention.
8. LangGraph checkpoint isolation.
9. Job application resume ownership validation.
"""

import uuid
import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.core.auth import create_access_token
from backend.app.api.v1.rag import index_webpage, IndexPageRequest
from backend.app.db.models import UserModel


client = TestClient(app)


@pytest.fixture(scope="module", autouse=True)
def _manage_test_client():
    with client:
        yield


ALICE_ID = "usr_alice01"
BOB_ID = "usr_bob02"

ALICE_TOKEN = create_access_token({
    "sub": ALICE_ID,
    "email": "alice@nexus.local",
    "name": "Alice Chen",
})

BOB_TOKEN = create_access_token({
    "sub": BOB_ID,
    "email": "bob@nexus.local",
    "name": "Bob Researcher",
})

ALICE_HEADERS = {
    "Authorization": f"Bearer {ALICE_TOKEN}"
}

BOB_HEADERS = {
    "Authorization": f"Bearer {BOB_TOKEN}"
}


# ============================================================
# TEST 1: RAG Document and Vector Search Isolation
# ============================================================

@pytest.mark.asyncio
async def test_rag_document_and_vector_search_multi_user_isolation():
    """Verify Alice's indexed documents and vector chunks are invisible to Bob."""

    alice_doc_req = IndexPageRequest(
        title="Alice Confidential Research Note",
        url="https://internal.nexus.local/alice/confidential-v1",
        domain="internal.nexus.local",
        cleanedText=(
            "Project Quantum Leap: Alice's proprietary quantum factoring experiments. "
            "Internal confidential key: ALICE_SECRET_DELTA_99."
        ),
    )

    alice_user = UserModel(
        id=ALICE_ID,
        email="alice@nexus.local",
        name="Alice Chen",
    )

    doc_res = await index_webpage(
        alice_doc_req,
        current_user=alice_user,
    )

    alice_doc_id = doc_res.document_id

    # Alice must see her own document.
    alice_list = client.get(
        "/api/v1/rag/documents",
        headers=ALICE_HEADERS,
    )

    assert alice_list.status_code == 200

    alice_doc_ids = [
        d["id"] for d in alice_list.json()["documents"]
    ]

    assert alice_doc_id in alice_doc_ids

    # Bob must not see Alice's document.
    bob_list = client.get(
        "/api/v1/rag/documents",
        headers=BOB_HEADERS,
    )

    assert bob_list.status_code == 200

    bob_doc_ids = [
        d["id"] for d in bob_list.json()["documents"]
    ]

    assert alice_doc_id not in bob_doc_ids

    # Bob cannot retrieve Alice's confidential content.
    bob_search = client.post(
        "/api/v1/rag/search",
        headers=BOB_HEADERS,
        json={
            "query": "ALICE_SECRET_DELTA_99 Quantum Leap",
            "limit": 5,
        },
    )

    assert bob_search.status_code == 200
    assert len(bob_search.json()["results"]) == 0

    # Bob cannot delete Alice's document.
    bob_del = client.delete(
        f"/api/v1/rag/documents/{alice_doc_id}",
        headers=BOB_HEADERS,
    )

    assert bob_del.status_code == 404
    assert "not authorized to delete" in bob_del.json()["detail"]


# ============================================================
# TEST 2: Agent Session and Step Isolation
# ============================================================

def test_agent_session_and_step_multi_user_isolation():
    """Verify Bob cannot view or manipulate Alice's agent sessions."""

    sess_res = client.post(
        "/api/v1/agent/session",
        headers=ALICE_HEADERS,
        json={
            "goal": "Alice proprietary workflow test",
            "url": "https://example.com/alice",
            "title": "Alice Page",
        },
    )

    assert sess_res.status_code == 200

    session_id = sess_res.json()["sessionId"]

    # Alice can inspect her own session.
    alice_get = client.get(
        f"/api/v1/agent/session/{session_id}",
        headers=ALICE_HEADERS,
    )

    assert alice_get.status_code == 200
    assert alice_get.json()["userId"] == ALICE_ID

    # Bob cannot inspect Alice's session.
    bob_get = client.get(
        f"/api/v1/agent/session/{session_id}",
        headers=BOB_HEADERS,
    )

    assert bob_get.status_code == 404
    assert "not authorized" in bob_get.json()["detail"]

    # Bob cannot execute a step in Alice's session.
    bob_step = client.post(
        "/api/v1/agent/step",
        headers=BOB_HEADERS,
        json={
            "sessionId": session_id,
            "goal": "Malicious hijacking step",
            "url": "https://example.com/alice",
            "title": "Alice Page",
            "elements": [],
        },
    )

    assert bob_step.status_code == 403

    detail_msg = bob_step.json()["detail"].lower()

    assert (
        "not authorized" in detail_msg
        or "access denied" in detail_msg
    )


# ============================================================
# TEST 3: Agent Approval and Verification Isolation
# ============================================================

def test_agent_approval_gate_and_verification_isolation():
    """Verify Bob cannot approve or verify actions in Alice's session."""

    sess_res = client.post(
        "/api/v1/agent/session",
        headers=ALICE_HEADERS,
        json={
            "goal": "Alice payment action",
            "url": "https://example.com/checkout",
            "title": "Checkout",
        },
    )

    assert sess_res.status_code == 200

    session_id = sess_res.json()["sessionId"]

    step_res = client.post(
        "/api/v1/agent/step",
        headers=ALICE_HEADERS,
        json={
            "sessionId": session_id,
            "goal": "Click purchase button",
            "url": "https://example.com/checkout",
            "title": "Checkout",
            "elements": [
                {
                    "nexusId": "btn-pay",
                    "tagName": "button",
                    "text": "Confirm Payment $100",
                    "selector": "button#pay",
                    "isInteractive": True,
                    "isVisible": True,
                }
            ],
        },
    )

    assert step_res.status_code == 200

    action_id = step_res.json().get(
        "action", {}
    ).get("actionId", "act-1")

    # Bob cannot approve Alice's action.
    bob_appr = client.post(
        "/api/v1/agent/approval",
        headers=BOB_HEADERS,
        json={
            "sessionId": session_id,
            "actionId": action_id,
            "approved": True,
        },
    )

    assert bob_appr.status_code == 403

    # Bob cannot verify Alice's action.
    bob_verify = client.post(
        "/api/v1/agent/verify",
        headers=BOB_HEADERS,
        json={
            "sessionId": session_id,
            "actionId": action_id,
            "actionType": "CLICK",
            "success": True,
            "executionTimeMs": 50,
            "domChanged": True,
        },
    )

    assert bob_verify.status_code == 403


# ============================================================
# TEST 4: LangGraph Checkpoint Isolation
# ============================================================

def test_langgraph_checkpoint_snapshot_isolation():
    """Verify Bob cannot read Alice's LangGraph checkpoint snapshots."""

    sess_res = client.post(
        "/api/v1/agent/session",
        headers=ALICE_HEADERS,
        json={
            "goal": "Alice checkpoint graph test",
            "url": "https://example.com",
            "title": "Home",
        },
    )

    assert sess_res.status_code == 200

    session_id = sess_res.json()["sessionId"]

    # Bob cannot access Alice's checkpoint.
    bob_cp = client.get(
        f"/api/v1/agent/session/{session_id}/checkpoint",
        headers=BOB_HEADERS,
    )

    assert bob_cp.status_code == 404
    assert "not authorized" in bob_cp.json()["detail"]


# ============================================================
# TEST 5: Job Application Resume Ownership
# ============================================================

def test_job_application_resume_ownership():
    """Prevent cross-user resume association in job applications."""

    suffix = uuid.uuid4().hex[:8]

    resume_id = None
    created_apps = []

    try:

        # 1. Alice uploads her own resume.
        upload = client.post(
            "/api/v1/jobs/resumes/upload",
            headers=ALICE_HEADERS,
            files={
                "file": (
                    "alice_resume.txt",
                    b"Alice Chen\nSoftware Engineer\n"
                    b"Skills: Python, FastAPI, PostgreSQL\n"
                    b"Education: Bachelor of Technology\n"
                    b"Experience: Software development projects",
                    "text/plain",
                )
            },
            data={
                "name": f"Security Test Resume {suffix}"
            },
        )

        assert upload.status_code == 200, upload.text

        resume_id = upload.json()["resume"]["id"]

        payload = {
            "company": "Nexus Security Test",
            "role": "Software Engineer",
            "url": f"https://example.com/jobs/{suffix}",
            "resume_id": resume_id,
        }

        # 2. Alice can associate her own resume.
        own = client.post(
            "/api/v1/jobs/applications",
            headers=ALICE_HEADERS,
            json=payload,
        )

        assert own.status_code == 200, own.text

        created_apps.append(
            (
                ALICE_HEADERS,
                own.json()["application"]["id"],
            )
        )

        # 3. Bob cannot associate Alice's resume.
        foreign = client.post(
            "/api/v1/jobs/applications",
            headers=BOB_HEADERS,
            json=payload,
        )

        # Register unexpected successful creation for cleanup.
        if foreign.status_code == 200:
            created_apps.append(
                (
                    BOB_HEADERS,
                    foreign.json()["application"]["id"],
                )
            )

        assert foreign.status_code == 404, foreign.text

        # 4. A nonexistent resume must also be rejected.
        missing = client.post(
            "/api/v1/jobs/applications",
            headers=ALICE_HEADERS,
            json={
                **payload,
                "resume_id": f"missing_{suffix}",
            },
        )

        assert missing.status_code == 404, missing.text

        # Foreign and nonexistent resume errors must match.
        assert (
            foreign.json()["detail"]
            == missing.json()["detail"]
        )

        # 5. Applications without a resume remain supported.
        no_resume = client.post(
            "/api/v1/jobs/applications",
            headers=BOB_HEADERS,
            json={
                "company": "Nexus Security Test",
                "role": "Backend Engineer",
                "url": (
                    f"https://example.com/jobs/no-resume-{suffix}"
                ),
            },
        )

        assert no_resume.status_code == 200, no_resume.text

        created_apps.append(
            (
                BOB_HEADERS,
                no_resume.json()["application"]["id"],
            )
        )

    finally:

        # Clean up only applications created by this test.
        for headers, application_id in created_apps:
            client.delete(
                f"/api/v1/jobs/applications/{application_id}",
                headers=headers,
            )

        # Clean up only the resume created by this test.
        if resume_id:
            client.delete(
                f"/api/v1/jobs/resumes/{resume_id}",
                headers=ALICE_HEADERS,
            )