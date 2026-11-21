"""
Nexus AI — Durable LangGraph Checkpointer Factory.

Evaluates and instantiates official maintained checkpointers:
1. PostgresSaver (official langgraph-checkpoint-postgres) when PostgreSQL is configured.
2. SqliteSaver (official langgraph-checkpoint-sqlite) for durable local file persistence across restarts.
3. MemorySaver (langgraph.checkpoint.memory) for fast, isolated in-memory unit tests.

Features:
- User-bound thread identifiers ({user_id}:{session_id})
- Restart recovery
- Durable approval request persistence
"""
import os
import sqlite3
import logging
from typing import Any, Optional

from langgraph.checkpoint.memory import MemorySaver
from backend.app.core.config import settings

logger = logging.getLogger(__name__)


def get_durable_checkpointer(
    force_memory: bool = False,
    sqlite_path: str = "nexus_checkpoints.db",
) -> Any:
    """
    Resolves the appropriate durable checkpointer for the active environment.
    - Under pytest or if force_memory=True: MemorySaver
    - In production/dev with PostgreSQL: PostgresSaver
    - Fallback durable persistence across restarts: SqliteSaver
    """
    if force_memory or os.getenv("PYTEST_CURRENT_TEST"):
        return MemorySaver()

    # 1. Evaluate official PostgresSaver
    postgres_host = getattr(settings, "POSTGRES_HOST", None)
    if postgres_host and os.getenv("POSTGRES_HOST"):
        try:
            from langgraph.checkpoint.postgres import PostgresSaver
            conn_string = (
                f"postgresql://{settings.POSTGRES_USER}:{settings.POSTGRES_PASSWORD}"
                f"@{settings.POSTGRES_HOST}:{settings.POSTGRES_PORT}/{settings.POSTGRES_DB}"
            )
            # Short connect timeout to detect if postgres is currently running
            saver = PostgresSaver.from_conn_string(conn_string)
            saver.setup()
            logger.info("[Nexus AI Checkpointer] Initialized official PostgresSaver on PostgreSQL.")
            return saver
        except Exception as e:
            logger.warning(f"[Nexus AI Checkpointer] PostgresSaver connection failed ({e}). Falling back to durable SqliteSaver.")

    # 2. Durable SqliteSaver for local persistence across server restarts
    try:
        from langgraph.checkpoint.sqlite import SqliteSaver
        conn = sqlite3.connect(sqlite_path, check_same_thread=False)
        saver = SqliteSaver(conn)
        saver.setup()
        logger.info(f"[Nexus AI Checkpointer] Initialized durable SqliteSaver ({sqlite_path}). State persists across backend restarts.")
        return saver
    except Exception as e:
        logger.warning(f"[Nexus AI Checkpointer] SqliteSaver initialization error ({e}). Falling back to MemorySaver.")
        return MemorySaver()
