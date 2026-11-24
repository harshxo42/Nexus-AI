"""
Nexus AI — Milestone 8: Durable LangGraph Checkpointing & Backend Restart Recovery Test
Verifies:
1. Official maintained SqliteSaver persists state to durable disk storage.
2. Agent workflow executes through Observe -> Plan -> Decide -> Validate -> pauses at Approve.
3. Consequential action triggers LangGraph HITL interrupt and saves checkpoint to SQLite.
4. Simulated backend process restart: orchestrator instance is destroyed and recreated.
5. Fresh orchestrator connects to the same durable database and restores the checkpoint state.
6. User approval is resumed via Command(resume=...) on the new orchestrator without losing state.
7. Post-approval verification executes successfully to completion.
"""
import os
import sqlite3
import pytest
from langgraph.checkpoint.sqlite import SqliteSaver

from backend.app.agent.langgraph_agent import NexusAgentOrchestrator
from backend.app.agent.mock_adapter import DeterministicMockDecisionAdapter

TEST_CHECKPOINT_DB = "test_restart_checkpoints.db"


@pytest.fixture(autouse=True)
def cleanup_test_db():
    """Ensure clean test database before and after each test."""
    if os.path.exists(TEST_CHECKPOINT_DB):
        try:
            os.remove(TEST_CHECKPOINT_DB)
        except Exception:
            pass
    yield
    if os.path.exists(TEST_CHECKPOINT_DB):
        try:
            os.remove(TEST_CHECKPOINT_DB)
        except Exception:
            pass


def test_durable_checkpoint_and_backend_restart_recovery():
    """Verify state persistence across process restarts using official SqliteSaver."""
    # ── 1. Start Server Instance #1 ──────────────────────────────────────────
    conn1 = sqlite3.connect(TEST_CHECKPOINT_DB, check_same_thread=False)
    saver1 = SqliteSaver(conn1)
    saver1.setup()

    orchestrator1 = NexusAgentOrchestrator(
        engine=DeterministicMockDecisionAdapter(),
        checkpointer=saver1,
    )

    user_id = "usr_alice01"
    sess = orchestrator1.create_session(
        goal="Purchase flight ticket with human approval gate",
        url="https://airline.example.com/checkout",
        title="Airline Checkout",
        user_id=user_id,
    )
    session_id = sess["sessionId"]

    # Run step that proposes high-impact purchase action (triggers HITL interrupt)
    step1_res = orchestrator1.run_step(
        {
            "sessionId": session_id,
            "goal": "Click purchase button to buy ticket",
            "url": "https://airline.example.com/checkout",
            "title": "Airline Checkout",
            "elements": [
                {
                    "nexusId": "btn-buy-flight",
                    "tagName": "button",
                    "text": "Buy Ticket $450",
                    "selector": "button#checkout",
                    "isInteractive": True,
                    "isVisible": True,
                }
            ],
        },
        user_id=user_id,
    )

    assert step1_res["status"] == "APPROVAL_REQUIRED"
    assert step1_res["success"] is True
    assert "action" in step1_res
    action = step1_res["action"]
    action_id = action["actionId"]
    assert action["impactLevel"] == "high" or action["requiresApproval"] is True

    # Verify checkpoint exists in saver1
    thread_id = f"{user_id}:{session_id}"
    cp_state1 = orchestrator1.get_checkpoint_state(session_id, user_id=user_id)
    assert cp_state1 is not None
    assert "action" in cp_state1["values"]

    # Close connection for server 1
    conn1.close()

    # ── 2. Simulate Backend Server Crash / Restart ───────────────────────────
    # Destroy orchestrator 1 completely
    del orchestrator1
    del saver1

    # ── 3. Start Fresh Server Instance #2 (connected to the same SQLite DB) ──
    conn2 = sqlite3.connect(TEST_CHECKPOINT_DB, check_same_thread=False)
    saver2 = SqliteSaver(conn2)
    saver2.setup()

    orchestrator2 = NexusAgentOrchestrator(
        engine=DeterministicMockDecisionAdapter(),
        checkpointer=saver2,
    )

    # Verify orchestrator 2 has no in-memory active_sessions initially
    assert session_id not in orchestrator2.active_sessions

    # 4. Inspect session from fresh orchestrator: restores from durable checkpoint!
    recovered_session = orchestrator2.get_session(session_id, user_id=user_id)
    assert recovered_session is not None
    assert recovered_session["sessionId"] == session_id
    assert recovered_session["userId"] == user_id

    # 5. Inspect checkpoint snapshot from fresh orchestrator
    recovered_cp = orchestrator2.get_checkpoint_state(session_id, user_id=user_id)
    assert recovered_cp is not None
    recovered_action = recovered_cp["values"].get("action")
    assert recovered_action is not None
    assert recovered_action["actionId"] == action_id

    # 6. Resume approval on fresh orchestrator instance
    resume_res = orchestrator2.resume_approval(
        session_id=session_id,
        action_id=action_id,
        approved=True,
        user_id=user_id,
    )

    assert resume_res["status"] == "APPROVED"
    assert resume_res["resumed"] is True

    # 7. Post-action verification on fresh orchestrator
    verify_res = orchestrator2.verify_action(
        {
            "sessionId": session_id,
            "actionId": action_id,
            "actionType": "CLICK",
            "success": True,
            "executionTimeMs": 95,
            "domChanged": True,
            "verifiedStateChange": "BOOKING_CONFIRMED",
        },
        user_id=user_id,
    )

    assert verify_res["status"] == "VERIFIED"
    assert verify_res["success"] is True
    assert verify_res["verified"] is True

    conn2.close()


def test_production_checkpointer_fail_closed_prevents_silent_downgrade(monkeypatch):
    """
    Task 2 requirement: Ensure production cannot silently downgrade from PostgreSQL to SQLite or MemorySaver.
    When NEXUS_ENV=production, factory must raise RuntimeError if PostgreSQL is unavailable or if memory saver is requested.
    """
    from backend.app.agent.checkpoint_factory import get_durable_checkpointer

    # 1. MemorySaver strictly forbidden in production
    monkeypatch.setenv("NEXUS_ENV", "production")
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)

    with pytest.raises(RuntimeError) as exc_info:
        get_durable_checkpointer(force_memory=True)
    assert "MemorySaver is strictly forbidden in production" in str(exc_info.value)

    # 2. If PostgreSQL is unconfigured in production, must fail closed
    monkeypatch.delenv("POSTGRES_HOST", raising=False)
    with pytest.raises(RuntimeError) as exc_info2:
        get_durable_checkpointer(force_memory=False)
    assert "Production fail-closed" in str(exc_info2.value)

    # 3. If PostgreSQL host is invalid or unreachable, must raise RuntimeError, never silently downgrade
    monkeypatch.setenv("POSTGRES_HOST", "invalid.nonexistent.internal.host")
    with pytest.raises(RuntimeError) as exc_info3:
        get_durable_checkpointer(force_memory=False)
    assert "Silent downgrade to SQLite or MemorySaver is strictly prohibited in production" in str(exc_info3.value)

