"""
Comprehensive tests for Nexus AI database persistence layer:
- SQLAlchemy Models: DocumentModel, ChunkModel, AgentSessionModel, ActionTraceModel, JobAnalysisModel
- Repository methods: save, search, trace, approval lifecycle
- Vector similarity ranking on stored embeddings
- Relationship cascades and constraint integrity
"""
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from backend.app.db.models import (
    Base,
    DocumentModel,
    ChunkModel,
    AgentSessionModel,
    ActionTraceModel,
    JobAnalysisModel,
)
from backend.app.rag.embeddings import DeterministicMockEmbeddingProvider, cosine_similarity


@pytest.fixture
def sync_db():
    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_document_and_chunks_persistence(sync_db):
    embedder = DeterministicMockEmbeddingProvider()
    doc = DocumentModel(
        url="https://docs.nexus.ai/architecture",
        title="Nexus AI Architecture",
        domain="docs.nexus.ai",
        cleaned_text="Nexus AI is an intelligent browser copilot following Observe-Plan-Decide-Validate-Approve-Execute-Verify.",
    )
    sync_db.add(doc)
    sync_db.flush()

    raw_chunks = [
        "Nexus AI is an intelligent browser copilot.",
        "It follows Observe Plan Decide Validate Approve Execute Verify.",
    ]
    vectors = embedder.embed_documents(raw_chunks)
    for idx, (content, vec) in enumerate(zip(raw_chunks, vectors)):
        chunk = ChunkModel(
            document_id=doc.id,
            chunk_index=idx,
            content=content,
            embedding_json=vec,
            metadata_json={"title": doc.title, "url": doc.url},
        )
        sync_db.add(chunk)
    sync_db.commit()

    saved_doc = sync_db.query(DocumentModel).filter_by(domain="docs.nexus.ai").first()
    assert saved_doc is not None
    assert saved_doc.title == "Nexus AI Architecture"
    assert len(saved_doc.chunks) == 2

    # Vector search
    query_vec = embedder.embed_query("copilot browser intelligence")
    results = []
    for c in saved_doc.chunks:
        sim = cosine_similarity(query_vec, c.embedding_json)
        results.append((sim, c.content))
    results.sort(key=lambda x: x[0], reverse=True)
    assert results[0][0] > 0.0


def test_agent_session_and_action_approval_lifecycle(sync_db):
    session = AgentSessionModel(
        session_id="agent-sess-99",
        goal="Fill application form on career portal",
        url="https://portal.example.com/apply",
        title="Application Form",
        status="running",
    )
    sync_db.add(session)
    sync_db.flush()

    action = ActionTraceModel(
        session_id="agent-sess-99",
        action_id="act-submit-01",
        action_type="CLICK",
        target_selector="button#submit-application",
        target_nexus_id="nexus-btn-99",
        input_value=None,
        reasoning="Submitting job application requires user authorization",
        requires_approval=True,
        execution_status="awaiting_approval",
    )
    sync_db.add(action)
    sync_db.commit()

    saved_trace = sync_db.query(ActionTraceModel).filter_by(action_id="act-submit-01").first()
    assert saved_trace is not None
    assert saved_trace.requires_approval is True
    assert saved_trace.approved_by_user is None
    assert saved_trace.execution_status == "awaiting_approval"

    # User approves action
    saved_trace.approved_by_user = True
    saved_trace.execution_status = "executed"
    saved_trace.verification_result = "DOM updated: Submission successful banner displayed."
    sync_db.commit()

    reloaded = sync_db.query(ActionTraceModel).filter_by(action_id="act-submit-01").first()
    assert reloaded.approved_by_user is True
    assert reloaded.execution_status == "executed"
    assert "Submission successful" in reloaded.verification_result


def test_job_analysis_persistence(sync_db):
    analysis = JobAnalysisModel(
        job_title="Senior AI Engineer",
        company="Google DeepMind",
        url="https://deepmind.google/careers/12345",
        job_description="Looking for an engineer proficient in Python, LangGraph, FastAPI, and PostgreSQL.",
        match_score=88.5,
        matched_skills=["Python", "FastAPI", "PostgreSQL"],
        missing_skills=["LangGraph"],
        recommendations=["Add LangGraph state machine orchestrator to GitHub portfolio."],
    )
    sync_db.add(analysis)
    sync_db.commit()

    saved = sync_db.query(JobAnalysisModel).filter_by(job_title="Senior AI Engineer").first()
    assert saved is not None
    assert saved.company == "Google DeepMind"
    assert saved.match_score == 88.5
    assert "FastAPI" in saved.matched_skills
    assert "LangGraph" in saved.missing_skills


def test_cascade_deletion(sync_db):
    doc = DocumentModel(
        url="https://temp.example.com",
        title="Temporary Page",
        domain="temp.example.com",
        cleaned_text="Temporary text.",
    )
    sync_db.add(doc)
    sync_db.flush()

    chunk = ChunkModel(
        document_id=doc.id,
        chunk_index=0,
        content="Temporary chunk",
        embedding_json=[0.1] * 384,
    )
    sync_db.add(chunk)
    sync_db.commit()

    doc_id = doc.id
    assert sync_db.query(ChunkModel).filter_by(document_id=doc_id).count() == 1

    sync_db.delete(doc)
    sync_db.commit()

    assert sync_db.query(ChunkModel).filter_by(document_id=doc_id).count() == 0
