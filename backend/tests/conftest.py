"""
Pytest configuration for Nexus AI tests.
Automatically ensures database schema initialization before running tests.
"""
import pytest
from backend.app.db.session import init_db


@pytest.fixture(autouse=True)
async def setup_test_database():
    """Ensure database schema is created before running any test."""
    await init_db()
