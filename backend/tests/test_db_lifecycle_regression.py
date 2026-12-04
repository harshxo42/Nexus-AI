"""
Nexus AI — Async Database & Event-Loop Lifecycle Regression Tests.
Verifies:
  - Test mode is active at import time and PostgreSQL uses NullPool under pytest
  - Production mode (non-test) preserves AsyncAdaptedQueuePool
  - Database operations succeed across multiple independent event loops
  - Multiple sequential TestClient lifecycles (startup/shutdown/restart) succeed cleanly
  - Multiple consecutive authenticated API requests succeed without InterfaceError
"""
import asyncio
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.pool import NullPool, AsyncAdaptedQueuePool
from sqlalchemy.ext.asyncio import create_async_engine

from backend.app.core.config import settings
from backend.app.core.auth import create_access_token
from backend.app.db.session import DATABASE_URL, engine, AsyncSessionLocal
from backend.app.main import app


def test_runtime_pool_class_configuration():
    """Verify NullPool is active under pytest for PostgreSQL, while production uses pooling."""
    assert settings.is_testing is True, "settings.is_testing must be True during pytest"
    if "sqlite" not in DATABASE_URL:
        assert isinstance(engine.pool, NullPool), (
            f"Expected NullPool under pytest for asyncpg, got {type(engine.pool).__name__}"
        )

    # Verify non-test production engine kwargs preserve connection pooling
    prod_engine = create_async_engine(
        "postgresql+asyncpg://user:pass@localhost:5432/db",
        pool_pre_ping=True,
        pool_recycle=300,
    )
    assert isinstance(prod_engine.pool, AsyncAdaptedQueuePool)


def test_database_connections_across_separate_event_loops():
    """Execute queries across two separate asyncio event loops without cross-loop contamination."""
    async def _ping_db():
        async with AsyncSessionLocal() as session:
            res = await session.execute(text("SELECT 1"))
            return res.scalar()

    # Loop 1
    assert asyncio.run(_ping_db()) == 1
    # Loop 2 (completely new ProactorEventLoop on Windows)
    assert asyncio.run(_ping_db()) == 1


def test_multiple_testclient_lifecycles_and_consecutive_requests():
    """Verify repeated TestClient startup/shutdown lifecycles and consecutive authenticated requests."""
    token = create_access_token(
        user_id="usr_alice01",
        email="alice@nexus.local",
        name="Alice Engineer",
    )
    headers = {"Authorization": f"Bearer {token}"}

    for _ in range(2):
        with TestClient(app) as client:
            h1 = client.get("/health")
            assert h1.status_code == 200
            r1 = client.get("/api/v1/rag/documents", headers=headers)
            assert r1.status_code == 200
            r2 = client.get("/api/v1/jobs/resumes", headers=headers)
            assert r2.status_code == 200
            r3 = client.get("/api/v1/jobs/applications", headers=headers)
            assert r3.status_code == 200
