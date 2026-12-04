from typing import List, Dict, Any, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError
from sqlalchemy import select, update, delete, func
from backend.app.db.models import (
    DocumentModel,
    ChunkModel,
    AgentSessionModel,
    ActionTraceModel,
    JobAnalysisModel,
    ResumeModel,
    JobApplicationModel,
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
    user_id: Optional[str] = None,
) -> DocumentModel:
    """
    Persist document metadata and text chunks with vector embeddings.
    Deduplication: Scoped per user if user_id is provided. If a document with the same URL
    exists for this user, its metadata is updated and existing chunks are replaced.
    """
    # Deduplication check by URL and user_id
    if user_id:
        stmt = select(DocumentModel).where(DocumentModel.url == url, DocumentModel.user_id == user_id)
    else:
        stmt = select(DocumentModel).where(DocumentModel.url == url)

    res = await db.execute(stmt)
    existing_doc = res.scalar_one_or_none()

    if existing_doc:
        doc = existing_doc
        doc.title = title
        doc.domain = domain
        doc.cleaned_text = cleaned_text
        if user_id:
            doc.user_id = user_id
        # Delete old chunks
        await db.execute(delete(ChunkModel).where(ChunkModel.document_id == doc.id))
        await db.flush()
    else:
        doc = DocumentModel(
            url=url,
            title=title,
            domain=domain,
            cleaned_text=cleaned_text,
            user_id=user_id,
        )
        db.add(doc)
        await db.flush()

    for idx, (chunk, vec) in enumerate(zip(chunks, vectors)):
        chunk_model = ChunkModel(
            document_id=doc.id,
            chunk_index=idx,
            content=chunk.get("content", ""),
            embedding_json=vec,
            embedding_vec=vec,
            metadata_json=chunk.get("metadata", {}),
        )
        db.add(chunk_model)

    await db.flush()
    return doc


async def list_documents(
    db: AsyncSession,
    limit: int = 50,
    user_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """List saved documents with their associated chunk counts scoped to user."""
    stmt = (
        select(
            DocumentModel.id,
            DocumentModel.title,
            DocumentModel.url,
            DocumentModel.domain,
            DocumentModel.created_at,
            DocumentModel.user_id,
            func.count(ChunkModel.id).label("chunks_count"),
        )
        .outerjoin(ChunkModel, DocumentModel.id == ChunkModel.document_id)
    )

    if user_id is not None:
        stmt = stmt.where(DocumentModel.user_id == user_id)

    stmt = (
        stmt.group_by(DocumentModel.id)
        .order_by(DocumentModel.created_at.desc())
        .limit(limit)
    )
    res = await db.execute(stmt)
    rows = res.all()
    return [
        {
            "id": r.id,
            "title": r.title,
            "url": r.url,
            "domain": r.domain,
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "chunks_count": r.chunks_count,
            "user_id": r.user_id,
        }
        for r in rows
    ]


async def delete_document(
    db: AsyncSession,
    document_id: int,
    user_id: Optional[str] = None,
) -> bool:
    """Delete a document and its cascading chunks by ID, ensuring user authorization."""
    stmt = select(DocumentModel).where(DocumentModel.id == document_id)
    if user_id is not None:
        stmt = stmt.where(DocumentModel.user_id == user_id)

    res = await db.execute(stmt)
    doc = res.scalar_one_or_none()
    if not doc:
        return False
    await db.delete(doc)
    await db.flush()
    return True


async def search_chunks_by_vector(
    db: AsyncSession,
    query_vector: List[float],
    limit: int = 5,
    min_similarity: Optional[float] = None,
    user_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Semantic vector search over chunks scoped to user_id.
    Uses pgvector's HNSW cosine distance operator (<=>) in PostgreSQL.
    Falls back gracefully to in-memory cosine similarity in SQLite / test environments.
    """
    bind = db.get_bind() if hasattr(db, "get_bind") else None
    dialect_name = getattr(getattr(bind, "dialect", None), "name", None)

    # 1. Native pgvector path for PostgreSQL
    if dialect_name == "postgresql":
        try:
            cos_dist = ChunkModel.embedding_vec.cosine_distance(query_vector)
            stmt = (
                select(
                    ChunkModel,
                    DocumentModel,
                    (1 - cos_dist).label("similarity"),
                )
                .join(DocumentModel, ChunkModel.document_id == DocumentModel.id)
                .where(ChunkModel.embedding_vec.is_not(None))
            )
            if user_id is not None:
                stmt = stmt.where(DocumentModel.user_id == user_id)

            stmt = stmt.order_by(cos_dist).limit(limit * 2 if min_similarity else limit)
            result = await db.execute(stmt)
            rows = result.all()

            scored = []
            for chunk, doc, sim in rows:
                sim_float = round(float(sim), 4)
                if min_similarity is not None and sim_float < min_similarity:
                    continue
                scored.append({
                    "chunk_id": chunk.id,
                    "document_id": doc.id,
                    "title": doc.title,
                    "url": doc.url,
                    "domain": doc.domain,
                    "content": chunk.content,
                    "similarity": sim_float,
                    "metadata": chunk.metadata_json or {},
                    "user_id": doc.user_id,
                })
            return scored[:limit]
        except Exception:
            pass

    # 2. Universal fallback path (SQLite or fallback)
    stmt_fallback = select(ChunkModel, DocumentModel).join(
        DocumentModel, ChunkModel.document_id == DocumentModel.id
    )
    if user_id is not None:
        stmt_fallback = stmt_fallback.where(DocumentModel.user_id == user_id)

    result = await db.execute(stmt_fallback)
    rows = result.all()

    scored: List[Dict[str, Any]] = []
    for chunk, doc in rows:
        vec = chunk.embedding_vec if chunk.embedding_vec is not None else chunk.embedding_json
        if vec:
            sim = cosine_similarity(query_vector, vec)
            if min_similarity is not None and sim < min_similarity:
                continue
            scored.append({
                "chunk_id": chunk.id,
                "document_id": doc.id,
                "title": doc.title,
                "url": doc.url,
                "domain": doc.domain,
                "content": chunk.content,
                "similarity": round(sim, 4),
                "metadata": chunk.metadata_json or {},
                "user_id": doc.user_id,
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
    user_id: Optional[str] = None,
) -> ActionTraceModel:
    res = await db.execute(select(AgentSessionModel).where(AgentSessionModel.session_id == session_id))
    session = res.scalar_one_or_none()

    if not session:
        session = AgentSessionModel(
            session_id=session_id,
            user_id=user_id,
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
        if user_id:
            session.user_id = user_id
        if title:
            session.title = title

    action_trace = ActionTraceModel(
        session_id=session_id,
        action_id=action.get("id", f"act-{action.get('type')}-0"),
        action_type=action.get("type", "UNKNOWN"),
        target_selector=action.get("target_selector"),
        target_nexus_id=action.get("target_nexus_id"),
        input_value=action.get("input_value"),
        reasoning=action.get("reasoning"),
        requires_approval=action.get("requires_approval", False),
        execution_status="approved" if not action.get("requires_approval") else "proposed",
    )
    db.add(action_trace)
    await db.flush()
    return action_trace


async def update_action_approval(
    db: AsyncSession,
    action_id: str,
    approved: bool,
    verification_result: Optional[str] = None,
) -> Optional[ActionTraceModel]:
    stmt = (
        update(ActionTraceModel)
        .where(ActionTraceModel.action_id == action_id)
        .values(
            approved_by_user=approved,
            execution_status="executed" if approved else "rejected",
            verification_result=verification_result or ("User approved" if approved else "User rejected"),
        )
    )
    await db.execute(stmt)
    await db.flush()
    res = await db.execute(select(ActionTraceModel).where(ActionTraceModel.action_id == action_id))
    return res.scalar_one_or_none()


async def get_agent_session(
    db: AsyncSession,
    session_id: str,
    user_id: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    stmt = select(AgentSessionModel).where(AgentSessionModel.session_id == session_id)
    if user_id is not None:
        stmt = stmt.where(AgentSessionModel.user_id == user_id)

    res = await db.execute(stmt)
    session = res.scalar_one_or_none()
    if not session:
        return None

    traces_res = await db.execute(
        select(ActionTraceModel)
        .where(ActionTraceModel.session_id == session_id)
        .order_by(ActionTraceModel.id)
    )
    traces = traces_res.scalars().all()

    return {
        "session_id": session.session_id,
        "user_id": session.user_id,
        "goal": session.goal,
        "url": session.url,
        "title": session.title,
        "status": session.status,
        "created_at": session.created_at.isoformat() if session.created_at else None,
        "actions": [
            {
                "action_id": a.action_id,
                "action_type": a.action_type,
                "target_selector": a.target_selector,
                "target_nexus_id": a.target_nexus_id,
                "input_value": a.input_value,
                "reasoning": a.reasoning,
                "requires_approval": a.requires_approval,
                "approved_by_user": a.approved_by_user,
                "execution_status": a.execution_status,
                "verification_result": a.verification_result,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in traces
        ],
    }


async def update_agent_session_status(
    db: AsyncSession,
    session_id: str,
    status: str,
) -> bool:
    stmt = (
        update(AgentSessionModel)
        .where(AgentSessionModel.session_id == session_id)
        .values(status=status)
    )
    await db.execute(stmt)
    await db.flush()
    return True


async def update_action_trace_execution(
    db: AsyncSession,
    action_id: str,
    execution_status: str,
    verification_result: str,
) -> bool:
    stmt = (
        update(ActionTraceModel)
        .where(ActionTraceModel.action_id == action_id)
        .values(
            execution_status=execution_status,
            verification_result=verification_result,
        )
    )
    await db.execute(stmt)
    await db.flush()
    return True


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
    user_id: Optional[str] = None,
) -> JobAnalysisModel:
    analysis = JobAnalysisModel(
        user_id=user_id,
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


async def list_job_analyses(
    db: AsyncSession,
    user_id: Optional[str] = None,
    limit: int = 50,
) -> List[JobAnalysisModel]:
    stmt = select(JobAnalysisModel)
    if user_id is not None:
        stmt = stmt.where(JobAnalysisModel.user_id == user_id)
    stmt = stmt.order_by(JobAnalysisModel.created_at.desc()).limit(limit)
    res = await db.execute(stmt)
    return list(res.scalars().all())


# ==========================================
# Milestone 9: Resume Management Repository
# ==========================================

async def create_resume(
    db: AsyncSession,
    resume_id: str,
    user_id: str,
    filename: str,
    name: str,
    category: str,
    raw_text: str,
    parsed_data: Dict[str, Any],
    embedding_vec: Optional[List[float]] = None,
) -> ResumeModel:
    resume = ResumeModel(
        id=resume_id,
        user_id=user_id,
        filename=filename,
        name=name,
        category=category,
        raw_text=raw_text,
        parsed_data=parsed_data,
        embedding_json=embedding_vec,
        embedding_vec=embedding_vec,
    )
    db.add(resume)
    await db.flush()
    return resume


async def get_resume(
    db: AsyncSession,
    resume_id: str,
    user_id: Optional[str] = None,
) -> Optional[ResumeModel]:
    stmt = select(ResumeModel).where(ResumeModel.id == resume_id)
    if user_id is not None:
        stmt = stmt.where(ResumeModel.user_id == user_id)
    res = await db.execute(stmt)
    return res.scalar_one_or_none()


async def list_resumes(
    db: AsyncSession,
    user_id: str,
    limit: int = 50,
) -> List[ResumeModel]:
    stmt = (
        select(ResumeModel)
        .where(ResumeModel.user_id == user_id)
        .order_by(ResumeModel.created_at.desc())
        .limit(limit)
    )
    res = await db.execute(stmt)
    return list(res.scalars().all())


async def delete_resume(
    db: AsyncSession,
    resume_id: str,
    user_id: str,
) -> bool:
    stmt = delete(ResumeModel).where(ResumeModel.id == resume_id, ResumeModel.user_id == user_id)
    res = await db.execute(stmt)
    await db.flush()
    return res.rowcount > 0


# ==========================================
# Milestone 9: Job Application Tracker Repository
# ==========================================

async def create_job_application(
    db: AsyncSession,
    user_id: str,
    company: str,
    role: str,
    url: Optional[str] = None,
    location: Optional[str] = None,
    workplace_type: Optional[str] = "onsite",
    salary_range: Optional[str] = None,
    job_description: Optional[str] = None,
    resume_id: Optional[str] = None,
    match_score: Optional[float] = None,
    match_breakdown: Optional[Dict[str, Any]] = None,
    status: str = "saved",
    notes: Optional[str] = None,
) -> JobApplicationModel:
    # Prevent duplicate tracked entries for the same user + canonical job URL
    if url:
        existing_stmt = (
            select(JobApplicationModel)
            .where(
                JobApplicationModel.user_id == user_id,
                JobApplicationModel.url == url,
                JobApplicationModel.is_duplicate.is_(False),
            )
            .order_by(JobApplicationModel.id.desc())
            .limit(1)
        )
        existing_res = await db.execute(existing_stmt)
        existing = existing_res.scalars().first()
        if existing:
            existing.company = company
            existing.role = role
            if location:
                existing.location = location
            if workplace_type:
                existing.workplace_type = workplace_type
            if job_description:
                existing.job_description = job_description
            if resume_id:
                existing.resume_id = resume_id
            if match_score is not None:
                existing.match_score = match_score
            if match_breakdown is not None:
                existing.match_breakdown = match_breakdown
            await db.flush()
            return existing

    app = JobApplicationModel(
        user_id=user_id,
        company=company,
        role=role,
        url=url,
        location=location,
        workplace_type=workplace_type,
        salary_range=salary_range,
        job_description=job_description,
        resume_id=resume_id,
        match_score=match_score,
        match_breakdown=match_breakdown,
        status=status,
        notes=notes,
    )
    try:
        async with db.begin_nested():
            db.add(app)
            await db.flush()
        return app
    except IntegrityError:
        if url:
            retry_stmt = (
                select(JobApplicationModel)
                .where(
                    JobApplicationModel.user_id == user_id,
                    JobApplicationModel.url == url,
                    JobApplicationModel.is_duplicate.is_(False),
                )
                .order_by(JobApplicationModel.id.desc())
                .limit(1)
            )
            retry_res = await db.execute(retry_stmt)
            existing = retry_res.scalars().first()
            if existing:
                return existing
        raise


async def list_job_applications(
    db: AsyncSession,
    user_id: str,
    status: Optional[str] = None,
    limit: int = 100,
) -> List[JobApplicationModel]:
    stmt = select(JobApplicationModel).where(JobApplicationModel.user_id == user_id)
    if status:
        stmt = stmt.where(JobApplicationModel.status == status)
    stmt = stmt.order_by(JobApplicationModel.created_at.desc()).limit(limit)
    res = await db.execute(stmt)
    return list(res.scalars().all())


async def get_job_application(
    db: AsyncSession,
    application_id: int,
    user_id: Optional[str] = None,
) -> Optional[JobApplicationModel]:
    stmt = select(JobApplicationModel).where(JobApplicationModel.id == application_id)
    if user_id is not None:
        stmt = stmt.where(JobApplicationModel.user_id == user_id)
    res = await db.execute(stmt)
    return res.scalar_one_or_none()


async def update_job_application(
    db: AsyncSession,
    application_id: int,
    user_id: str,
    **updates,
) -> Optional[JobApplicationModel]:
    app = await get_job_application(db, application_id, user_id=user_id)
    if not app:
        return None
    for field, val in updates.items():
        if hasattr(app, field) and val is not None:
            setattr(app, field, val)
    await db.flush()
    return app


async def delete_job_application(
    db: AsyncSession,
    application_id: int,
    user_id: str,
) -> bool:
    stmt = delete(JobApplicationModel).where(
        JobApplicationModel.id == application_id,
        JobApplicationModel.user_id == user_id,
    )
    res = await db.execute(stmt)
    await db.flush()
    return res.rowcount > 0

