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
    Index,
    text,
)
from sqlalchemy.orm import relationship
from pgvector.sqlalchemy import Vector
from backend.app.db.session import Base

def utc_now():
    return datetime.datetime.now(datetime.timezone.utc)

class UserModel(Base):
    __tablename__ = "nexus_users"

    id = Column(String(64), primary_key=True, index=True)  # e.g., 'usr_alice01', 'usr_bob02' or provider sub
    email = Column(String(256), unique=True, index=True, nullable=False)
    name = Column(String(256), nullable=False)
    picture = Column(String(1024), nullable=True)
    provider = Column(String(64), default="local", nullable=False)  # 'local', 'google'
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    documents = relationship("DocumentModel", back_populates="user", cascade="all, delete-orphan")
    sessions = relationship("AgentSessionModel", back_populates="user", cascade="all, delete-orphan")
    job_analyses = relationship("JobAnalysisModel", back_populates="user", cascade="all, delete-orphan")
    refresh_tokens = relationship("RefreshTokenModel", back_populates="user", cascade="all, delete-orphan")
    resumes = relationship("ResumeModel", back_populates="user", cascade="all, delete-orphan")
    job_applications = relationship("JobApplicationModel", back_populates="user", cascade="all, delete-orphan")


class RefreshTokenModel(Base):
    __tablename__ = "nexus_refresh_tokens"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    token_hash = Column(String(128), unique=True, index=True, nullable=False)
    user_id = Column(String(64), ForeignKey("nexus_users.id", ondelete="CASCADE"), nullable=False, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    revoked = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    user = relationship("UserModel", back_populates="refresh_tokens")


class DocumentModel(Base):
    __tablename__ = "nexus_documents"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    user_id = Column(String(64), ForeignKey("nexus_users.id", ondelete="CASCADE"), nullable=True, index=True)
    url = Column(String(2048), nullable=False, index=True)
    title = Column(String(512), nullable=False)
    domain = Column(String(256), nullable=False, index=True)
    cleaned_text = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    user = relationship("UserModel", back_populates="documents")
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
    user_id = Column(String(64), ForeignKey("nexus_users.id", ondelete="CASCADE"), nullable=True, index=True)
    session_id = Column(String(128), unique=True, index=True, nullable=False)
    goal = Column(Text, nullable=False)
    url = Column(String(2048), nullable=False)
    title = Column(String(512), nullable=True)
    status = Column(String(64), default="idle", nullable=False)  # idle, running, awaiting_approval, completed, cancelled, error
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    user = relationship("UserModel", back_populates="sessions")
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
    user_id = Column(String(64), ForeignKey("nexus_users.id", ondelete="CASCADE"), nullable=True, index=True)
    job_title = Column(String(512), nullable=False)
    company = Column(String(256), nullable=True)
    url = Column(String(2048), nullable=True)
    job_description = Column(Text, nullable=False)
    match_score = Column(Float, nullable=False)
    matched_skills = Column(JSON, nullable=False)  # List[str]
    missing_skills = Column(JSON, nullable=False)  # List[str]
    recommendations = Column(JSON, nullable=True)   # List[str]
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    user = relationship("UserModel", back_populates="job_analyses")


class NexusCheckpointModel(Base):
    """Durable LangGraph StateGraph checkpoint persistence."""
    __tablename__ = "nexus_checkpoints"

    id = Column(Integer, primary_key=True, autoincrement=True)
    thread_id = Column(String(128), index=True, nullable=False)
    checkpoint_ns = Column(String(128), default="", nullable=False)
    checkpoint_id = Column(String(128), index=True, nullable=False)
    parent_checkpoint_id = Column(String(128), nullable=True)
    user_id = Column(String(64), ForeignKey("nexus_users.id", ondelete="CASCADE"), nullable=True, index=True)
    checkpoint_data = Column(JSON, nullable=False)
    metadata_data = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=True)


class NexusCheckpointWriteModel(Base):
    """Durable LangGraph pending writes persistence."""
    __tablename__ = "nexus_checkpoint_writes"

    id = Column(Integer, primary_key=True, autoincrement=True)
    thread_id = Column(String(128), index=True, nullable=False)
    checkpoint_ns = Column(String(128), default="", nullable=False)
    checkpoint_id = Column(String(128), index=True, nullable=False)
    task_id = Column(String(128), nullable=False)
    idx = Column(Integer, nullable=False)
    channel = Column(String(128), nullable=False)
    write_data = Column(JSON, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class ResumeModel(Base):
    __tablename__ = "nexus_resumes"

    id = Column(String(64), primary_key=True, index=True)
    user_id = Column(String(64), ForeignKey("nexus_users.id", ondelete="CASCADE"), nullable=False, index=True)
    filename = Column(String(256), nullable=False)
    name = Column(String(256), nullable=False)
    category = Column(String(64), default="General", nullable=False)  # "Full Stack", "Backend", "AI/ML", "DevOps"
    raw_text = Column(Text, nullable=False)
    parsed_data = Column(JSON, nullable=False)  # skills, education, experience, projects
    embedding_json = Column(JSON, nullable=True)  # List[float] fallback
    embedding_vec = Column(Vector(768), nullable=True)  # pgvector representation
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    user = relationship("UserModel", back_populates="resumes")
    applications = relationship("JobApplicationModel", back_populates="resume")


class JobApplicationModel(Base):
    __tablename__ = "nexus_job_applications"
    __table_args__ = (
        Index(
            "uq_job_app_user_url",
            "user_id",
            "url",
            unique=True,
            postgresql_where=text("url IS NOT NULL AND is_duplicate IS FALSE"),
            sqlite_where=text("url IS NOT NULL AND is_duplicate IS FALSE"),
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    user_id = Column(String(64), ForeignKey("nexus_users.id", ondelete="CASCADE"), nullable=False, index=True)
    company = Column(String(256), nullable=False)
    role = Column(String(512), nullable=False)
    url = Column(String(2048), nullable=True)
    location = Column(String(256), nullable=True)
    workplace_type = Column(String(64), default="onsite", nullable=True)  # remote, hybrid, onsite
    salary_range = Column(String(256), nullable=True)
    job_description = Column(Text, nullable=True)
    resume_id = Column(String(64), ForeignKey("nexus_resumes.id", ondelete="SET NULL"), nullable=True, index=True)
    match_score = Column(Float, nullable=True)
    match_breakdown = Column(JSON, nullable=True)  # breakdown of skill, semantic, eligibility scores
    status = Column(String(64), default="saved", nullable=False)  # saved, applied, interviewing, offered, rejected
    is_duplicate = Column(Boolean, default=False, server_default=text("false"), nullable=False)
    notes = Column(Text, nullable=True)
    applied_date = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    user = relationship("UserModel", back_populates="job_applications")
    resume = relationship("ResumeModel", back_populates="applications")

