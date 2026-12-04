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
from urllib.parse import quote

from langgraph.checkpoint.memory import MemorySaver
from backend.app.core.config import settings

logger = logging.getLogger(__name__)


_active_postgres_cm: Optional[Any] = None


def _register_active_postgres_saver(saver: Any, cm: Any) -> None:
    """Tracks active PostgresSaver context manager and binds an idempotent close method to saver."""
    global _active_postgres_cm
    if _active_postgres_cm is not None and _active_postgres_cm is not cm:
        try:
            _active_postgres_cm.__exit__(None, None, None)
        except Exception:
            pass
    _active_postgres_cm = cm

    def _close_saver():
        global _active_postgres_cm
        nonlocal cm
        if cm is not None:
            active_cm = cm
            cm = None
            if _active_postgres_cm is active_cm:
                _active_postgres_cm = None
            try:
                active_cm.__exit__(None, None, None)
            except Exception:
                pass

    saver.close = _close_saver


def close_durable_checkpointer() -> None:
    """Closes any active PostgresSaver connection opened by the factory (idempotent & double-close safe)."""
    global _active_postgres_cm
    if _active_postgres_cm is not None:
        cm_to_close = _active_postgres_cm
        _active_postgres_cm = None
        try:
            cm_to_close.__exit__(None, None, None)
            logger.info("[Nexus AI Checkpointer] Closed active PostgresSaver connection.")
        except Exception as e:
            logger.warning(f"[Nexus AI Checkpointer] Error closing PostgresSaver connection: {e}")


def get_durable_checkpointer(
    force_memory: bool = False,
    sqlite_path: str = "nexus_checkpoints.db",
) -> Any:
    """
    Resolves the appropriate durable checkpointer for the active environment.
    - Under pytest or if force_memory=True: MemorySaver (dev/test only)
    - In production with PostgreSQL: PostgresSaver (mandatory)
    - Fallback durable persistence across restarts: SqliteSaver (dev/test only)
    """
    # Fail-closed guard: in production, silent downgrades to SQLite or MemorySaver are forbidden.
    is_production = (
        getattr(settings, "NEXUS_ENV", "development").lower() == "production"
        or os.getenv("NEXUS_ENV", "").lower() == "production"
    )

    if is_production and not os.getenv("PYTEST_CURRENT_TEST"):
        if force_memory:
            raise RuntimeError(
                "[Nexus AI Security] MemorySaver is strictly forbidden in production. "
                "Production requires durable PostgreSQL checkpointing."
            )

        env_host = os.getenv("POSTGRES_HOST")
        if not env_host or not getattr(settings, "POSTGRES_HOST", None):
            raise RuntimeError(
                "[Nexus AI Security] Production fail-closed: POSTGRES_HOST is not configured. "
                "Silent downgrade to SQLite or MemorySaver is strictly prohibited in production."
            )

        host = env_host
        port = os.getenv("POSTGRES_PORT") or getattr(settings, "POSTGRES_PORT", 5432)
        user = quote(os.getenv("POSTGRES_USER") or getattr(settings, "POSTGRES_USER", "nexus_admin"), safe="")
        password = quote(os.getenv("POSTGRES_PASSWORD") or getattr(settings, "POSTGRES_PASSWORD", "nexus_secure_pass"), safe="")
        db = os.getenv("POSTGRES_DB") or getattr(settings, "POSTGRES_DB", "nexus_db")

        try:
            from langgraph.checkpoint.postgres import PostgresSaver
            conn_string = f"postgresql://{user}:{password}@{host}:{port}/{db}?connect_timeout=10"
            ssl_mode = os.getenv("POSTGRES_SSL_MODE") or getattr(settings, "POSTGRES_SSL_MODE", None)
            if ssl_mode:
                conn_string += f"&sslmode={ssl_mode}"
            cm = PostgresSaver.from_conn_string(conn_string)
            saver = cm.__enter__()
            saver.setup()
            _register_active_postgres_saver(saver, cm)
            logger.info("[Nexus AI Checkpointer] Initialized official PostgresSaver on PostgreSQL (Production).")
            return saver
        except Exception as e:
            raise RuntimeError(
                f"[Nexus AI Security] Production fail-closed: PostgresSaver failed to connect to PostgreSQL ({e}). "
                "Silent downgrade to SQLite or MemorySaver is strictly prohibited in production."
            ) from e

    if force_memory or os.getenv("PYTEST_CURRENT_TEST"):
        return MemorySaver()

    # 1. Evaluate official PostgresSaver for non-production environments with PostgreSQL available
    postgres_host = getattr(settings, "POSTGRES_HOST", None)
    if postgres_host and os.getenv("POSTGRES_HOST"):
        try:
            from langgraph.checkpoint.postgres import PostgresSaver
            conn_string = (
                f"postgresql://{quote(settings.POSTGRES_USER, safe='')}"
                f":{quote(settings.POSTGRES_PASSWORD, safe='')}"
                f"@{settings.POSTGRES_HOST}:{settings.POSTGRES_PORT}/{settings.POSTGRES_DB}"
                f"?connect_timeout=10"
            )
            ssl_mode = os.getenv("POSTGRES_SSL_MODE") or getattr(settings, "POSTGRES_SSL_MODE", None)
            if ssl_mode:
                conn_string += f"&sslmode={ssl_mode}"
            # Short connect timeout to detect if postgres is currently running
            cm = PostgresSaver.from_conn_string(conn_string)
            saver = cm.__enter__()
            saver.setup()
            _register_active_postgres_saver(saver, cm)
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
