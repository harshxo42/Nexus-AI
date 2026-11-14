from typing import List, Dict, Any, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from backend.app.db.models import (
    DocumentModel,
    ChunkModel,
    AgentSessionModel,
    ActionTraceModel,
    JobAnalysisModel,
)
from backend.app.rag.embeddings import cosine_similarity

async def save_document_and_chunks(
    db: AsyncSession,
    url: str,
    title: str,
    domain: str,
    cleaned_text: str,
    chunks: List[Dict[str, Any]],
    vectors: List[List[float]],
) -> DocumentModel:
    doc = DocumentModel(
        url=url,
        title=title,
        domain=domain,
        cleaned_text=cleaned_text,
    )
    db.add(doc)
    await db.flush()

    for idx, (chunk, vec) in enumerate(zip(chunks, vectors)):
        chunk_model = ChunkModel(
            document_id=doc.id,
            chunk_index=idx,
            content=chunk.get("content", ""),
            embedding_json=vec,
            metadata_json=chunk.get("metadata", {}),
        )
        db.add(chunk_model)

    await db.flush()
    return doc

async def search_chunks_by_vector(
    db: AsyncSession,
    query_vector: List[float],
    limit: int = 5,
) -> List[Dict[str, Any]]:
    # Fetch chunk records
    result = await db.execute(select(ChunkModel, DocumentModel).join(DocumentModel, ChunkModel.document_id == DocumentModel.id))
    rows = result.all()
    
    scored: List[Dict[str, Any]] = []
    for chunk, doc in rows:
        if chunk.embedding_json:
            sim = cosine_similarity(query_vector, chunk.embedding_json)
            scored.append({
                "chunk_id": chunk.id,
                "document_id": doc.id,
                "title": doc.title,
                "url": doc.url,
                "domain": doc.domain,
                "content": chunk.content,
                "similarity": round(sim, 4),
                "metadata": chunk.metadata_json or {},
            })

    scored.sort(key=lambda x: x["similarity"], reverse=True)
    return scored[:limit]

async def record_agent_session_and_action(
    db: AsyncSession,
    session_id: str,
    goal: str,
    url: str,
    title: Optional[str],
    action: Dict[str, Any],
) -> ActionTraceModel:
    # Ensure session exists
    res = await db.execute(select(AgentSessionModel).where(AgentSessionModel.session_id == session_id))
    session = res.scalar_one_or_none()
    
    if not session:
        session = AgentSessionModel(
            session_id=session_id,
            goal=goal,
            url=url,
            title=title,
            status="running",
        )
        db.add(session)
        await db.flush()
    else:
        session.status = "running"
        session.url = url
        if title:
            session.title = title

    action_trace = ActionTraceModel(
        session_id=session_id,
        action_id=action.get("actionId", f"act-{session_id}"),
        action_type=action.get("actionType", "UNKNOWN"),
        target_selector=action.get("targetSelector"),
        target_nexus_id=action.get("targetNexusId"),
        input_value=action.get("inputValue"),
        reasoning=action.get("reasoning"),
        requires_approval=action.get("requiresApproval", False),
        approved_by_user=None,
        execution_status="awaiting_approval" if action.get("requiresApproval") else "proposed",
    )
    db.add(action_trace)
    await db.flush()
    return action_trace

async def update_action_approval(
    db: AsyncSession,
    session_id: str,
    action_id: str,
    approved: bool,
    status: str,
    verification_result: Optional[str] = None,
) -> Optional[ActionTraceModel]:
    res = await db.execute(
        select(ActionTraceModel).where(
            ActionTraceModel.session_id == session_id,
            ActionTraceModel.action_id == action_id,
        )
    )
    trace = res.scalar_one_or_none()
    if trace:
        trace.approved_by_user = approved
        trace.execution_status = status
        if verification_result:
            trace.verification_result = verification_result
        await db.flush()
    return trace

async def save_job_analysis(
    db: AsyncSession,
    job_title: str,
    company: Optional[str],
    url: Optional[str],
    job_description: str,
    match_score: float,
    matched_skills: List[str],
    missing_skills: List[str],
    recommendations: Optional[List[str]] = None,
) -> JobAnalysisModel:
    analysis = JobAnalysisModel(
        job_title=job_title,
        company=company,
        url=url,
        job_description=job_description,
        match_score=match_score,
        matched_skills=matched_skills,
        missing_skills=missing_skills,
        recommendations=recommendations or [],
    )
    db.add(analysis)
    await db.flush()
    return analysis
