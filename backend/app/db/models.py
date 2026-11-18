import datetime
from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    Float,
    Boolean,
    DateTime,
    ForeignKey,
    JSON,
)
from sqlalchemy.orm import relationship
from pgvector.sqlalchemy import Vector
from backend.app.db.session import Base

def utc_now():
    return datetime.datetime.now(datetime.timezone.utc)

class DocumentModel(Base):
    __tablename__ = "nexus_documents"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    url = Column(String(2048), nullable=False, index=True)
    title = Column(String(512), nullable=False)
    domain = Column(String(256), nullable=False, index=True)
    cleaned_text = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    chunks = relationship("ChunkModel", back_populates="document", cascade="all, delete-orphan")


class ChunkModel(Base):
    __tablename__ = "nexus_chunks"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    document_id = Column(Integer, ForeignKey("nexus_documents.id", ondelete="CASCADE"), nullable=False, index=True)
    chunk_index = Column(Integer, nullable=False)
    content = Column(Text, nullable=False)
    embedding_json = Column(JSON, nullable=True)  # List[float] vector representation (portable fallback)
    embedding_vec = Column(Vector(768), nullable=True)  # pgvector vector(768) representation for cosine search
    metadata_json = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    document = relationship("DocumentModel", back_populates="chunks")


class AgentSessionModel(Base):
    __tablename__ = "nexus_agent_sessions"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    session_id = Column(String(128), unique=True, index=True, nullable=False)
    goal = Column(Text, nullable=False)
    url = Column(String(2048), nullable=False)
    title = Column(String(512), nullable=True)
    status = Column(String(64), default="idle", nullable=False)  # idle, running, awaiting_approval, completed, cancelled, error
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    actions = relationship("ActionTraceModel", back_populates="session", cascade="all, delete-orphan")


class ActionTraceModel(Base):
    __tablename__ = "nexus_action_traces"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    session_id = Column(String(128), ForeignKey("nexus_agent_sessions.session_id", ondelete="CASCADE"), nullable=False, index=True)
    action_id = Column(String(128), nullable=False, index=True)
    action_type = Column(String(64), nullable=False)
    target_selector = Column(String(512), nullable=True)
    target_nexus_id = Column(String(128), nullable=True)
    input_value = Column(Text, nullable=True)
    reasoning = Column(Text, nullable=True)
    requires_approval = Column(Boolean, default=False, nullable=False)
    approved_by_user = Column(Boolean, nullable=True)
    execution_status = Column(String(64), default="proposed", nullable=False)  # proposed, approved, rejected, executed, failed
    verification_result = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    session = relationship("AgentSessionModel", back_populates="actions")


class JobAnalysisModel(Base):
    __tablename__ = "nexus_job_analyses"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    job_title = Column(String(512), nullable=False)
    company = Column(String(256), nullable=True)
    url = Column(String(2048), nullable=True)
    job_description = Column(Text, nullable=False)
    match_score = Column(Float, nullable=False)
    matched_skills = Column(JSON, nullable=False)  # List[str]
    missing_skills = Column(JSON, nullable=False)  # List[str]
    recommendations = Column(JSON, nullable=True)   # List[str]
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
