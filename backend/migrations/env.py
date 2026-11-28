import os
import re
import sys
from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool
from alembic import context

# Ensure backend root is on sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from backend.app.core.config import settings
from backend.app.db.session import Base
import backend.app.db.models  # Register all models with Base.metadata

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

def get_sync_database_url() -> str:
    """
    Returns a psycopg3-compatible synchronous URL for Alembic migrations.

    Priority:
    1. DATABASE_URL environment variable (Render / Neon direct connection URL).
       - Normalises driver prefix to postgresql+psycopg://.
       - Converts asyncpg-specific ?ssl= to psycopg3 ?sslmode= to avoid
         "invalid connection option 'ssl'" on Render (the confirmed root cause).
    2. settings.PSYCOPG_DATABASE_URL — built from individual POSTGRES_* env vars,
       already using the correct ?sslmode= parameter for psycopg3.

    SQLite aiosqlite URLs are also handled for local dev fallback.
    """
    raw_env_url = os.getenv("DATABASE_URL", "")
    if raw_env_url:
        url = raw_env_url
        # Normalise driver prefix → postgresql+psycopg (psycopg3)
        for old, new in [
            ("postgresql+asyncpg://", "postgresql+psycopg://"),
            ("postgres://", "postgresql+psycopg://"),
        ]:
            if url.startswith(old):
                url = url.replace(old, new, 1)
                break
        # Strip plain postgresql:// → postgresql+psycopg:// (Neon direct URL)
        if url.startswith("postgresql://") and not url.startswith("postgresql+"):
            url = "postgresql+psycopg://" + url[len("postgresql://"):]
        # CRITICAL FIX: replace asyncpg-specific ?ssl= / &ssl= with psycopg3 ?sslmode= / &sslmode=
        # This was the root cause of "invalid connection option 'ssl'" on Render.
        url = re.sub(r"(\?|&)ssl=", r"\1sslmode=", url)
        return url

    # SQLite aiosqlite fallback (local dev without PostgreSQL)
    fallback_url = os.getenv("DATABASE_URL_FALLBACK", "")
    if fallback_url.startswith("sqlite+aiosqlite:///"):
        return fallback_url.replace("sqlite+aiosqlite:///", "sqlite:///", 1)

    # Use settings-computed psycopg3 URL — already has correct sslmode= parameter
    return settings.PSYCOPG_DATABASE_URL

sync_url = get_sync_database_url()
config.set_main_option("sqlalchemy.url", sync_url)

def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()

def run_migrations_online() -> None:
    configuration = config.get_section(config.config_ini_section, {})
    configuration["sqlalchemy.url"] = get_sync_database_url()
    
    connectable = engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata
        )

        with context.begin_transaction():
            context.run_migrations()

if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
