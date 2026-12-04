"""
Pytest configuration for Nexus AI tests.

The setup_test_database autouse fixture initialises the SQLAlchemy schema before
test functions run.  It is intentionally resilient: if the PostgreSQL server is
unreachable (e.g. inside a network-isolated sandbox) it logs a warning and
continues so that tests that use their own in-memory SQLite fixture (e2e_db,
etc.) are not blocked.
"""
import os
import asyncio
import logging

# Establish explicit test mode BEFORE importing backend.app.db.session so
# create_async_engine selects NullPool at import time (PYTEST_CURRENT_TEST
# is None during pytest collection).
os.environ.setdefault("NEXUS_TESTING", "1")

import pytest
from sqlalchemy.exc import InterfaceError
from backend.app.db.session import init_db, engine

logger = logging.getLogger(__name__)
_SCHEMA_INITIALIZED = False


@pytest.fixture(autouse=True)
async def setup_test_database():
    """
    Ensure the async database schema is initialized for tests and dispose
    connections on the owning event loop.

    Network/unreachable errors (e.g. sandboxed CI without DB) log a warning,
    whereas asyncpg InterfaceError / driver contamination fails clearly.
    """
    global _SCHEMA_INITIALIZED
    if _SCHEMA_INITIALIZED:
        return

    try:
        await asyncio.wait_for(init_db(), timeout=8.0)
        _SCHEMA_INITIALIZED = True
    except InterfaceError:
        raise
    except (asyncio.TimeoutError, ConnectionRefusedError, OSError) as exc:
        logger.warning(
            "[conftest] Database unreachable (%s: %s) — "
            "database-dependent tests may fail individually.",
            type(exc).__name__,
            exc,
        )
    finally:
        try:
            await engine.dispose()
        except Exception:
            pass

