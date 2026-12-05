import os
import logging
from typing import AsyncGenerator
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import declarative_base
from sqlalchemy.pool import NullPool
from backend.app.core.config import settings

logger = logging.getLogger(__name__)

Base = declarative_base()

def get_database_url() -> str:
    url = os.getenv("DATABASE_URL")
    if url:
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql+asyncpg://", 1)
        elif url.startswith("postgresql://") and not url.startswith("postgresql+asyncpg://"):
            url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
        elif url.startswith("sqlite:///") and not url.startswith("sqlite+aiosqlite:///"):
            url = url.replace("sqlite:///", "sqlite+aiosqlite:///", 1)
        return url
    
    # Check if local postgres is explicitly configured
    if os.getenv("POSTGRES_HOST") or os.getenv("POSTGRES_DB") or settings.is_production:
        if settings.is_production and not (os.getenv("POSTGRES_HOST") or settings.POSTGRES_HOST):
            raise RuntimeError(
                "[Nexus AI Security] Production fail-closed: POSTGRES_HOST must be configured. "
                "Silent downgrade to SQLite in production is forbidden."
            )
        return settings.DATABASE_URL

    # Default fallback to aiosqlite for zero-config offline local development & testing
    return "sqlite+aiosqlite:///./nexus_dev.db"

DATABASE_URL = get_database_url()

# SQLite requires check_same_thread=False; asyncpg gets bounded connect timeout (10s)
connect_args = {"check_same_thread": False} if "sqlite" in DATABASE_URL else {"timeout": 10}

# Under pytest, asyncpg connections must NOT be pooled across different function-scoped
# event loops and AnyIO TestClient worker threads (prevents asyncpg InterfaceError:
# "cannot perform operation: another operation is in progress").
engine_kwargs = {
    "echo": False,
    "future": True,
    "connect_args": connect_args,
}
if "sqlite" not in DATABASE_URL:
    if os.getenv("PYTEST_CURRENT_TEST") or settings.is_testing:
        engine_kwargs["poolclass"] = NullPool
    else:
        engine_kwargs["pool_pre_ping"] = True
        engine_kwargs["pool_recycle"] = 300

engine = create_async_engine(DATABASE_URL, **engine_kwargs)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)

async def init_db() -> None:
    """Create tables if they don't exist yet (for local development)."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # For SQLite zero-config development/testing, ensure user_id column exists on legacy tables
        if "sqlite" in DATABASE_URL:
            for table_name in ["nexus_documents", "nexus_agent_sessions", "nexus_job_analyses"]:
                try:
                    await conn.exec_driver_sql(f"ALTER TABLE {table_name} ADD COLUMN user_id VARCHAR(128)")
                except Exception:
                    pass
            try:
                await conn.exec_driver_sql(
                    "ALTER TABLE nexus_job_applications ADD COLUMN is_duplicate BOOLEAN NOT NULL DEFAULT 0"
                )
            except Exception as exc:
                if "duplicate column name" not in str(exc).lower():
                    raise
    logger.info(f"[Nexus AI] Database initialized successfully on {DATABASE_URL.split('@')[-1] if '@' in DATABASE_URL else DATABASE_URL}")

async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency for database session."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            try:
                await session.rollback()
            except Exception:
                pass
            raise
        finally:
            try:
                await session.close()
            except Exception:
                pass
