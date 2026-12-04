"""
Alembic Migration Chain & Schema Integrity Tests.
- Verifies linear single-head Alembic revision graph offline.
- Verifies collision-safe duplicate URL migration (including pre-existing #dup-1
  suffixes, 2048-char max-length URLs, multiple duplicate groups, and cross-user
  isolation) on SQLite via real Alembic upgrade AND on isolated temporary PostgreSQL.
- Verifies concurrent repository saves using separate database transactions.
"""
import asyncio
import os
import socket
import uuid
import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

from backend.app.db.session import Base
from backend.app.db.repository import create_job_application
import backend.app.db.models  # noqa: F401


def _get_alembic_config(db_url: str | None = None) -> Config:
    cfg = Config("alembic.ini")
    if db_url:
        cfg.set_main_option("sqlalchemy.url", db_url)
    return cfg


def _postgres_reachable() -> bool:
    host = os.getenv("POSTGRES_HOST", "127.0.0.1")
    port = int(os.getenv("POSTGRES_PORT", "5432"))
    try:
        with socket.create_connection((host, port), timeout=1.5):
            return True
    except OSError:
        return False


def test_alembic_revision_graph_is_linear_single_head():
    cfg = _get_alembic_config()
    script = ScriptDirectory.from_config(cfg)
    heads = script.get_heads()
    assert heads == ["e831a1f94012"], f"Expected single head e831a1f94012, got {heads}"

    revs = [rev.revision for rev in script.walk_revisions()]
    assert revs == [
        "e831a1f94012",
        "e1b2c3d4e5f6",
        "d7209ef5032b",
        "c6198df4921a",
        "30b4ff0605f1",
        "a5f4233684cb",
    ]


def test_sqlite_migration_collision_max_url_and_preservation(tmp_path, monkeypatch):
    """
    Reproduces the #dup-1 collision + 2048-char max URL scenario and verifies
    e831a1f94012 preserves 100% of original URLs and metadata without collision.
    """
    db_file = tmp_path / "mig_collision.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    cfg = _get_alembic_config(db_url)

    engine = create_engine(db_url)
    # Create legacy pre-index schema (at e1b2c3d4e5f6 without uq_job_app_user_url)
    Base.metadata.create_all(bind=engine)
    with engine.begin() as conn:
        conn.execute(text("DROP INDEX IF EXISTS uq_job_app_user_url"))
        conn.execute(
            text(
                "INSERT INTO nexus_users (id, email, name, provider, is_active, created_at, updated_at) "
                "VALUES ('u1', 'u1@example.com', 'U1', 'local', 1, '2026-01-01T00:00:00', '2026-01-01T00:00:00'), "
                "('u2', 'u2@example.com', 'U2', 'local', 1, '2026-01-01T00:00:00', '2026-01-01T00:00:00')"
            )
        )
        max_url = "https://example.com/jobs/" + ("x" * (2048 - len("https://example.com/jobs/")))
        assert len(max_url) == 2048
        # IDs 1,2: duplicate; ID 3: occupied #dup-1; ID 4: occupied #dup-2; IDs 5,6: 2048-char dup group; ID 7: u2 same URL
        conn.execute(
            text(
                "INSERT INTO nexus_job_applications (id, user_id, company, role, url, status, is_duplicate, notes, created_at, updated_at) VALUES "
                "(1, 'u1', 'Optum', 'AI Eng', 'https://example.com/job/100', 'saved', 0, 'note-1', '2026-01-01T00:00:00', '2026-01-01T00:00:00'), "
                "(2, 'u1', 'Optum', 'AI Eng', 'https://example.com/job/100', 'applied', 0, 'note-2', '2026-01-02T00:00:00', '2026-01-02T00:00:00'), "
                "(3, 'u1', 'Optum', 'AI Eng', 'https://example.com/job/100#dup-1', 'saved', 0, 'note-3', '2026-01-03T00:00:00', '2026-01-03T00:00:00'), "
                "(4, 'u1', 'Optum', 'AI Eng', 'https://example.com/job/100#dup-2', 'saved', 0, 'note-4', '2026-01-04T00:00:00', '2026-01-04T00:00:00'), "
                "(5, 'u1', 'Acme', 'ML Eng', :max_url, 'saved', 0, 'note-5', '2026-01-05T00:00:00', '2026-01-05T00:00:00'), "
                "(6, 'u1', 'Acme', 'ML Eng', :max_url, 'interviewing', 0, 'note-6', '2026-01-06T00:00:00', '2026-01-06T00:00:00'), "
                "(7, 'u2', 'Optum', 'AI Eng', 'https://example.com/job/100', 'saved', 0, 'note-7', '2026-01-07T00:00:00', '2026-01-07T00:00:00')"
            ),
            {"max_url": max_url},
        )

    command.stamp(cfg, "e1b2c3d4e5f6")
    command.upgrade(cfg, "head")
    command.upgrade(cfg, "head")  # idempotent repeat

    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT id, user_id, url, status, is_duplicate, notes FROM nexus_job_applications ORDER BY id")
        ).fetchall()
        assert len(rows) == 7
        # 100% original URL preservation (no truncation, no #dup rewrite)
        assert rows[0][2] == "https://example.com/job/100" and rows[0][4] == 1
        assert rows[1][2] == "https://example.com/job/100" and rows[1][4] == 0
        assert rows[2][2] == "https://example.com/job/100#dup-1" and rows[2][4] == 0
        assert rows[3][2] == "https://example.com/job/100#dup-2" and rows[3][4] == 0
        assert rows[4][2] == max_url and rows[4][4] == 1
        assert rows[5][2] == max_url and rows[5][4] == 0
        assert rows[6][2] == "https://example.com/job/100" and rows[6][4] == 0
        assert [r[5] for r in rows] == [f"note-{i}" for i in range(1, 8)]

    # Active duplicate insert for u1 must fail at DB level
    with pytest.raises(IntegrityError):
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO nexus_job_applications (user_id, company, role, url, status, is_duplicate, created_at, updated_at) "
                    "VALUES ('u1', 'Optum', 'AI Eng', 'https://example.com/job/100', 'saved', 0, '2026-01-08T00:00:00', '2026-01-08T00:00:00')"
                )
            )
    engine.dispose()


@pytest.fixture
def isolated_postgres_db(monkeypatch):
    if not _postgres_reachable():
        pytest.skip("PostgreSQL not reachable in this environment.")

    host = os.getenv("POSTGRES_HOST", "127.0.0.1")
    port = int(os.getenv("POSTGRES_PORT", "5432"))
    user = os.getenv("POSTGRES_USER", "nexus_admin")
    password = os.getenv("POSTGRES_PASSWORD", "nexus_secure_pass")
    admin_db = os.getenv("POSTGRES_DB", "nexus_db")
    tmp_db = f"nexus_mig_test_{uuid.uuid4().hex[:10]}"

    admin_url = f"postgresql+psycopg://{user}:{password}@{host}:{port}/{admin_db}?connect_timeout=10"
    tmp_url = f"postgresql+psycopg://{user}:{password}@{host}:{port}/{tmp_db}?connect_timeout=10"

    admin_engine = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin_engine.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{tmp_db}"'))

    monkeypatch.setenv("DATABASE_URL", tmp_url)
    engine = create_engine(tmp_url)
    try:
        yield tmp_url, engine
    finally:
        engine.dispose()
        with admin_engine.connect() as conn:
            conn.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = :db AND pid <> pg_backend_pid()"
                ),
                {"db": tmp_db},
            )
            conn.execute(text(f'DROP DATABASE IF EXISTS "{tmp_db}"'))
        admin_engine.dispose()


def test_postgres_fresh_database_alembic_upgrade_head_and_schema_parity(isolated_postgres_db):
    tmp_url, engine = isolated_postgres_db
    cfg = _get_alembic_config(tmp_url)

    command.upgrade(cfg, "head")
    command.upgrade(cfg, "head")  # idempotent repeat

    inspector = inspect(engine)
    db_tables = set(inspector.get_table_names())
    expected_tables = set(Base.metadata.tables.keys())
    missing_tables = expected_tables - db_tables
    assert not missing_tables, f"Missing tables after alembic upgrade head: {missing_tables}"

    for table_name, table in Base.metadata.tables.items():
        db_cols = {c["name"] for c in inspector.get_columns(table_name)}
        model_cols = {c.name for c in table.columns}
        missing_cols = model_cols - db_cols
        assert not missing_cols, f"Table {table_name} missing columns: {missing_cols}"

    idx_names = {i["name"] for i in inspector.get_indexes("nexus_job_applications")}
    assert "uq_job_app_user_url" in idx_names

    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO nexus_users (id, email, name, provider, is_active, created_at, updated_at) "
                "VALUES ('u1', 'u1@example.com', 'U1', 'local', true, NOW(), NOW()), "
                "('u2', 'u2@example.com', 'U2', 'local', true, NOW(), NOW())"
            )
        )
        conn.execute(
            text(
                "INSERT INTO nexus_job_applications (user_id, company, role, url, status, is_duplicate, created_at, updated_at) "
                "VALUES ('u1', 'Optum', 'AI Eng', 'https://linkedin.com/jobs/view/1/', 'saved', false, NOW(), NOW()), "
                "('u2', 'Optum', 'AI Eng', 'https://linkedin.com/jobs/view/1/', 'saved', false, NOW(), NOW())"
            )
        )

    with pytest.raises(IntegrityError):
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO nexus_job_applications (user_id, company, role, url, status, is_duplicate, created_at, updated_at) "
                    "VALUES ('u1', 'Optum', 'AI Eng', 'https://linkedin.com/jobs/view/1/', 'saved', false, NOW(), NOW())"
                )
            )


def test_postgres_legacy_create_all_collision_and_max_url_preservation(isolated_postgres_db):
    tmp_url, engine = isolated_postgres_db
    cfg = _get_alembic_config(tmp_url)

    command.upgrade(cfg, "d7209ef5032b")

    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(
        bind=engine,
        tables=[
            Base.metadata.tables["nexus_resumes"],
            Base.metadata.tables["nexus_job_applications"],
        ],
    )
    with engine.begin() as conn:
        conn.execute(text("DROP INDEX IF EXISTS uq_job_app_user_url"))
        conn.execute(
            text(
                "INSERT INTO nexus_users (id, email, name, provider, is_active, created_at, updated_at) "
                "VALUES ('u1', 'u1@example.com', 'U1', 'local', true, NOW(), NOW()), "
                "('u2', 'u2@example.com', 'U2', 'local', true, NOW(), NOW())"
            )
        )
        conn.execute(
            text(
                "INSERT INTO nexus_resumes (id, user_id, filename, name, category, raw_text, parsed_data, created_at, updated_at) "
                "VALUES ('res1', 'u1', 'cv.pdf', 'Main CV', 'AI/ML', 'Python', '{}'::json, NOW(), NOW())"
            )
        )
        max_url = "https://example.com/jobs/" + ("a" * (2048 - len("https://example.com/jobs/")))
        conn.execute(
            text(
                "INSERT INTO nexus_job_applications (id, user_id, company, role, url, status, is_duplicate, notes, resume_id, created_at, updated_at) VALUES "
                "(1, 'u1', 'Optum', 'AI Eng', 'https://example.com/job/100', 'saved', false, 'n1', 'res1', NOW(), NOW()), "
                "(2, 'u1', 'Optum', 'AI Eng', 'https://example.com/job/100', 'applied', false, 'n2', 'res1', NOW(), NOW()), "
                "(3, 'u1', 'Optum', 'AI Eng', 'https://example.com/job/100#dup-1', 'saved', false, 'n3', 'res1', NOW(), NOW()), "
                "(4, 'u1', 'Optum', 'AI Eng', 'https://example.com/job/100#dup-2', 'saved', false, 'n4', 'res1', NOW(), NOW()), "
                "(5, 'u1', 'Acme', 'ML Eng', :max_url, 'saved', false, 'n5', 'res1', NOW(), NOW()), "
                "(6, 'u1', 'Acme', 'ML Eng', :max_url, 'interviewing', false, 'n6', 'res1', NOW(), NOW()), "
                "(7, 'u2', 'Optum', 'AI Eng', 'https://example.com/job/100', 'saved', false, 'n7', NULL, NOW(), NOW())"
            ),
            {"max_url": max_url},
        )
        conn.execute(text("SELECT setval(pg_get_serial_sequence('nexus_job_applications', 'id'), 7)"))

    command.upgrade(cfg, "head")
    command.upgrade(cfg, "head")

    with engine.connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM nexus_resumes WHERE id = 'res1'")).scalar() == 1
        rows = conn.execute(
            text("SELECT id, user_id, url, status, is_duplicate, notes FROM nexus_job_applications ORDER BY id")
        ).fetchall()
        assert len(rows) == 7
        assert rows[0][2] == "https://example.com/job/100" and rows[0][4] is True
        assert rows[1][2] == "https://example.com/job/100" and rows[1][4] is False
        assert rows[2][2] == "https://example.com/job/100#dup-1" and rows[2][4] is False
        assert rows[3][2] == "https://example.com/job/100#dup-2" and rows[3][4] is False
        assert rows[4][2] == max_url and rows[4][4] is True
        assert rows[5][2] == max_url and rows[5][4] is False
        assert rows[6][2] == "https://example.com/job/100" and rows[6][4] is False
        assert [r[5] for r in rows] == [f"n{i}" for i in range(1, 8)]


@pytest.mark.asyncio
async def test_postgres_concurrent_tracker_saves_and_user_isolation(isolated_postgres_db):
    tmp_url, _ = isolated_postgres_db
    cfg = _get_alembic_config(tmp_url)
    command.upgrade(cfg, "head")

    async_url = tmp_url.replace("postgresql+psycopg://", "postgresql+asyncpg://", 1).split("?")[0]
    a_engine = create_async_engine(async_url)
    SessionMaker = async_sessionmaker(bind=a_engine, class_=AsyncSession, expire_on_commit=False)

    async with SessionMaker() as db:
        await db.execute(
            text(
                "INSERT INTO nexus_users (id, email, name, provider, is_active, created_at, updated_at) "
                "VALUES ('cu1', 'cu1@example.com', 'CU1', 'local', true, NOW(), NOW()), "
                "('cu2', 'cu2@example.com', 'CU2', 'local', true, NOW(), NOW())"
            )
        )
        await db.commit()

    shared_url = "https://www.linkedin.com/jobs/view/4492272926/"

    async def save_in_tx(uid: str, score: float):
        async with SessionMaker() as db:
            app = await create_job_application(
                db=db, user_id=uid, company="Optum", role="Associate AI Engineer", url=shared_url, match_score=score
            )
            await db.commit()
            return app.id

    await asyncio.gather(
        save_in_tx("cu1", 80.0),
        save_in_tx("cu1", 88.0),
        save_in_tx("cu2", 75.0),
        return_exceptions=False,
    )

    async with SessionMaker() as db:
        cu1_cnt = (
            await db.execute(
                text("SELECT COUNT(*) FROM nexus_job_applications WHERE user_id='cu1' AND is_duplicate=false")
            )
        ).scalar()
        cu2_cnt = (
            await db.execute(
                text("SELECT COUNT(*) FROM nexus_job_applications WHERE user_id='cu2' AND is_duplicate=false")
            )
        ).scalar()
        assert cu1_cnt == 1
        assert cu2_cnt == 1

    await a_engine.dispose()
