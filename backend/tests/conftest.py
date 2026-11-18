"""
Pytest configuration for Nexus AI tests.

The setup_test_database autouse fixture initialises the SQLAlchemy schema before
test functions run.  It is intentionally resilient: if the PostgreSQL server is
unreachable (e.g. inside a network-isolated sandbox) it logs a warning and
continues so that tests that use their own in-memory SQLite fixture (e2e_db,
etc.) are not blocked.
"""
import asyncio
import logging
import pytest
from backend.app.db.session import init_db

logger = logging.getLogger(__name__)


@pytest.fixture(autouse=True)
async def setup_test_database():
    """
    Ensure the async database schema is created before each test.

    If the database server is unreachable (network-isolated sandbox, CI without
    Docker, etc.) the fixture logs a warning and yields without blocking the
    test.  Tests that need a real database connection will fail on their own
    DB operations, keeping the failure reason clear.
    """
    try:
        await asyncio.wait_for(init_db(), timeout=5.0)
    except asyncio.TimeoutError:
        logger.warning(
            "[conftest] Database init timed out after 5 s — "
            "database-dependent tests may fail individually."
        )
    except Exception as exc:
        logger.warning(
            "[conftest] Database init skipped (%s: %s) — "
            "database-dependent tests may fail individually.",
            type(exc).__name__,
            exc,
        )

