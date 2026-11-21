"""
Nexus AI — Milestone 8: Multi-User Isolation & Anti-Tampering Test Suite
Verifies:
1. Strict data isolation between Alice (usr_alice01) and Bob (usr_bob02).
2. RAG Document isolation: Bob cannot list Alice's documents.
3. RAG Deletion IDOR prevention: Bob cannot delete Alice's documents.
4. RAG Vector Search isolation: Bob's queries never retrieve Alice's chunks.
5. Agent Session isolation: Bob cannot read Alice's session state.
6. Agent Approval Gate protection: Bob cannot authorize or reject Alice's actions.
7. Agent Verification hijacking prevention: Bob cannot report execution verification for Alice.
8. LangGraph Checkpoint isolation: Bob cannot inspect Alice's graph snapshots.
"""
import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.core.auth import create_access_token
from backend.app.api.v1.rag import index_webpage, IndexPageRequest
from backend.app.db.models import UserModel

client = TestClient(app)

ALICE_ID = "usr_alice01"
BOB_ID = "usr_bob02"

ALICE_TOKEN = create_access_token({"sub": ALICE_ID, "email": "alice@nexus.local", "name": "Alice Chen"})
BOB_TOKEN = create_access_token({"sub": BOB_ID, "email": "bob@nexus.local", "name": "Bob Researcher"})

ALICE_HEADERS = {"Authorization": f"Bearer {ALICE_TOKEN}"}
BOB_HEADERS = {"Authorization": f"Bearer {BOB_TOKEN}"}


@pytest.mark.asyncio
async def test_rag_document_and_vector_search_multi_user_isolation():
    """Verify Alice's indexed documents and vector chunks are invisible to Bob."""
    # Alice indexes a proprietary document
    alice_doc_req = IndexPageRequest(
        title="Alice Confidential Research Note",
        url="https://internal.nexus.local/alice/confidential-v1",
        domain="internal.nexus.local",
        cleanedText=(
            "Project Quantum Leap: Alice's proprietary quantum factoring experiments. "
            "Internal confidential key: ALICE_SECRET_DELTA_99."
        ),
    )
    alice_user = UserModel(id=ALICE_ID, email="alice@nexus.local", name="Alice Chen")
    doc_res = await index_webpage(alice_doc_req, current_user=alice_user)
    alice_doc_id = doc_res.document_id

    # 1. Alice lists documents: must see her document
    alice_list = client.get("/api/v1/rag/documents", headers=ALICE_HEADERS)
    assert alice_list.status_code == 200
    alice_doc_ids = [d["id"] for d in alice_list.json()["documents"]]
    assert alice_doc_id in alice_doc_ids

    # 2. Bob lists documents: MUST NOT see Alice's document
    bob_list = client.get("/api/v1/rag/documents", headers=BOB_HEADERS)
    assert bob_list.status_code == 200
    bob_doc_ids = [d["id"] for d in bob_list.json()["documents"]]
    assert alice_doc_id not in bob_doc_ids

    # 3. Bob attempts to search Alice's confidential content: returns 0 chunks
    bob_search = client.post(
        "/api/v1/rag/search",
        headers=BOB_HEADERS,
        json={"query": "ALICE_SECRET_DELTA_99 Quantum Leap", "limit": 5},
    )
    assert bob_search.status_code == 200
    assert len(bob_search.json()["results"]) == 0

    # 4. Bob attempts to delete Alice's document: MUST receive 404 / access denied
    bob_del = client.delete(f"/api/v1/rag/documents/{alice_doc_id}", headers=BOB_HEADERS)
    assert bob_del.status_code == 404
    assert "not authorized to delete" in bob_del.json()["detail"]


def test_agent_session_and_step_multi_user_isolation():
    """Verify Bob cannot view, manipulate, or intercept Alice's agent sessions."""
    # 1. Alice creates an agent session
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

    # 2. Alice inspects her session: succeeds
    alice_get = client.get(f"/api/v1/agent/session/{session_id}", headers=ALICE_HEADERS)
    assert alice_get.status_code == 200
    assert alice_get.json()["userId"] == ALICE_ID

    # 3. Bob attempts to inspect Alice's session: MUST receive 404
    bob_get = client.get(f"/api/v1/agent/session/{session_id}", headers=BOB_HEADERS)
    assert bob_get.status_code == 404
    assert "not authorized" in bob_get.json()["detail"]

    # 4. Bob attempts to run a step on Alice's session: MUST receive 403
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
    assert "not authorized" in detail_msg or "access denied" in detail_msg


def test_agent_approval_gate_and_verification_isolation():
    """Verify Bob cannot approve, reject, or verify actions in Alice's session."""
    # Alice creates a session and steps it to require approval
    sess_res = client.post(
        "/api/v1/agent/session",
        headers=ALICE_HEADERS,
        json={"goal": "Alice payment action", "url": "https://example.com/checkout", "title": "Checkout"},
    )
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
    action_id = step_res.json().get("action", {}).get("actionId", "act-1")

    # Bob attempts to approve Alice's pending action: MUST be rejected with 403
    bob_appr = client.post(
        "/api/v1/agent/approval",
        headers=BOB_HEADERS,
        json={"sessionId": session_id, "actionId": action_id, "approved": True},
    )
    assert bob_appr.status_code == 403

    # Bob attempts to verify Alice's action: MUST be rejected with 403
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


def test_langgraph_checkpoint_snapshot_isolation():
    """Verify Bob cannot read the checkpoint snapshot of Alice's agent graph."""
    sess_res = client.post(
        "/api/v1/agent/session",
        headers=ALICE_HEADERS,
        json={"goal": "Alice checkpoint graph test", "url": "https://example.com", "title": "Home"},
    )
    session_id = sess_res.json()["sessionId"]

    # Bob attempts to read Alice's checkpoint details
    bob_cp = client.get(f"/api/v1/agent/session/{session_id}/checkpoint", headers=BOB_HEADERS)
    assert bob_cp.status_code == 404
    assert "not authorized" in bob_cp.json()["detail"]
