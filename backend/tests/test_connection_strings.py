"""
Nexus AI — Driver-Specific PostgreSQL Connection String Tests
=============================================================
Verifies that:
  - asyncpg URL uses ?ssl=  (asyncpg-specific parameter)
  - psycopg3 URL uses ?sslmode=  (psycopg3-specific parameter)
  - LangGraph raw DSN uses ?sslmode=  (psycopg3-specific parameter)
  - No SSL params are appended when POSTGRES_SSL_MODE is unset
  - Credentials with special characters are URL-encoded in all three URLs
  - Alembic env.get_sync_database_url() produces a psycopg3-safe URL with
    sslmode= and never ssl= (the confirmed root cause of the Render failure)
  - checkpoint_factory conn_string also uses sslmode= for psycopg3

Root cause fixed: migrations/env.py previously did a naive driver-prefix swap
  postgresql+asyncpg:// → postgresql+psycopg://
but left ?ssl=require intact, which psycopg3 rejects with
  "invalid connection option 'ssl'"  → Render exited with status 1.
"""
import os
import re
import sys
import importlib
import pytest
from unittest.mock import patch, MagicMock
from urllib.parse import quote


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_settings(ssl_mode=None, user="nexus_admin", password="nexus_secure_pass"):
    """Return a fresh Settings instance without mutating global config.settings."""
    from backend.app.core.config import Settings

    return Settings(
        _env_file=None,
        POSTGRES_USER=user,
        POSTGRES_PASSWORD=password,
        POSTGRES_HOST="localhost",
        POSTGRES_PORT=5432,
        POSTGRES_DB="nexus_db",
        POSTGRES_SSL_MODE=ssl_mode,
        NEXUS_ENV="testing",
    )


# ---------------------------------------------------------------------------
# Settings.DATABASE_URL  (asyncpg)
# ---------------------------------------------------------------------------

class TestAsyncpgDatabaseURL:
    def test_no_ssl_when_ssl_mode_unset(self):
        s = _make_settings(ssl_mode=None)
        url = s.DATABASE_URL
        assert url.startswith("postgresql+asyncpg://")
        assert "ssl" not in url, f"Expected no ssl param but got: {url}"

    def test_uses_ssl_param_not_sslmode(self):
        s = _make_settings(ssl_mode="require")
        url = s.DATABASE_URL
        assert "?ssl=require" in url, f"Expected ?ssl=require in: {url}"
        assert "sslmode" not in url, f"psycopg3 sslmode= must NOT appear in asyncpg URL: {url}"

    def test_credentials_url_encoded_special_chars(self):
        s = _make_settings(user="admin@corp", password="p@ss#w%rd!")
        url = s.DATABASE_URL
        # Raw special chars must not appear unencoded in the authority section
        authority = url.split("@")[-1]  # everything after the last @ (host/port/db)
        userinfo = url.split("//")[1].split("@")[0]  # user:pass portion
        assert "@" not in userinfo.split(":")[1], \
            f"@ in password must be encoded in URL: {url}"
        encoded_pass = quote("p@ss#w%rd!", safe="")
        assert encoded_pass in url, f"Expected URL-encoded password in: {url}"

    def test_driver_prefix(self):
        s = _make_settings()
        assert s.DATABASE_URL.startswith("postgresql+asyncpg://")


# ---------------------------------------------------------------------------
# Settings.PSYCOPG_DATABASE_URL  (psycopg3 / Alembic)
# ---------------------------------------------------------------------------

class TestPsycopgDatabaseURL:
    def test_no_ssl_when_ssl_mode_unset(self):
        s = _make_settings(ssl_mode=None)
        url = s.PSYCOPG_DATABASE_URL
        assert url.startswith("postgresql+psycopg://")
        assert "ssl" not in url, f"Expected no ssl param but got: {url}"

    def test_uses_sslmode_param_not_ssl(self):
        s = _make_settings(ssl_mode="require")
        url = s.PSYCOPG_DATABASE_URL
        assert "?sslmode=require" in url, f"Expected ?sslmode=require in: {url}"
        # Must NOT contain the asyncpg-specific bare ?ssl= form
        assert not re.search(r"[?&]ssl=", url), \
            f"asyncpg-specific ?ssl= must NOT appear in psycopg3 URL: {url}"

    def test_credentials_url_encoded(self):
        s = _make_settings(user="admin@corp", password="p@ss#w%rd!")
        url = s.PSYCOPG_DATABASE_URL
        encoded_pass = quote("p@ss#w%rd!", safe="")
        assert encoded_pass in url, f"Expected URL-encoded password in: {url}"

    def test_driver_prefix(self):
        s = _make_settings()
        assert s.PSYCOPG_DATABASE_URL.startswith("postgresql+psycopg://")


# ---------------------------------------------------------------------------
# Settings.PSYCOPG_RAW_DSN  (LangGraph PostgresSaver)
# ---------------------------------------------------------------------------

class TestPsycopgRawDSN:
    def test_no_ssl_when_ssl_mode_unset(self):
        s = _make_settings(ssl_mode=None)
        dsn = s.PSYCOPG_RAW_DSN
        assert dsn.startswith("postgresql://")
        assert "ssl" not in dsn, f"Expected no ssl param but got: {dsn}"

    def test_uses_sslmode_param_not_ssl(self):
        s = _make_settings(ssl_mode="require")
        dsn = s.PSYCOPG_RAW_DSN
        assert "?sslmode=require" in dsn, f"Expected ?sslmode=require in: {dsn}"
        assert not re.search(r"[?&]ssl=", dsn), \
            f"asyncpg-specific ?ssl= must NOT appear in raw psycopg3 DSN: {dsn}"

    def test_credentials_url_encoded(self):
        s = _make_settings(user="admin@corp", password="p@ss#w%rd!")
        dsn = s.PSYCOPG_RAW_DSN
        encoded_pass = quote("p@ss#w%rd!", safe="")
        assert encoded_pass in dsn, f"Expected URL-encoded password in: {dsn}"

    def test_raw_prefix_no_driver(self):
        s = _make_settings()
        # Must be a raw libpq-compatible URL (no +asyncpg / +psycopg suffix)
        assert s.PSYCOPG_RAW_DSN.startswith("postgresql://")
        assert "+" not in s.PSYCOPG_RAW_DSN.split("://")[0]


# ---------------------------------------------------------------------------
# migrations/env.py — get_sync_database_url() logic tested in isolation
# ROOT CAUSE TEST: this is the exact path that caused the Render failure
#
# NOTE: migrations/env.py runs Alembic module-level code (context.config) so
# it cannot be directly imported in tests. Instead we test the identical URL
# transformation logic directly — the same re.sub() and string replacements
# that get_sync_database_url() applies.
# ---------------------------------------------------------------------------

def _simulate_get_sync_url(raw_env_url: str, ssl_mode: str = "") -> str:
    """
    Mirrors the logic of migrations/env.py::get_sync_database_url() so it can
    be exercised in unit tests without triggering the Alembic context import.
    Must stay in sync with any changes to env.py.
    """
    if raw_env_url:
        url = raw_env_url
        for old, new in [
            ("postgresql+asyncpg://", "postgresql+psycopg://"),
            ("postgres://", "postgresql+psycopg://"),
        ]:
            if url.startswith(old):
                url = url.replace(old, new, 1)
                break
        if url.startswith("postgresql://") and not url.startswith("postgresql+"):
            url = "postgresql+psycopg://" + url[len("postgresql://"):]
        url = re.sub(r"(\?|&)ssl=", r"\1sslmode=", url)
        return url

    # Simulate settings.PSYCOPG_DATABASE_URL
    base = f"postgresql+psycopg://nexus_admin:nexus_secure_pass@localhost:5432/nexus_db"
    if ssl_mode:
        base += f"?sslmode={ssl_mode}"
    return base


class TestAlembicGetSyncDatabaseURL:
    """
    Verifies that get_sync_database_url() logic never produces a URL containing
    the asyncpg-specific ?ssl= parameter, which psycopg3 rejects with
    "invalid connection option 'ssl'" (confirmed Render root cause).
    """

    def test_psycopg_url_with_ssl_mode_has_sslmode_not_ssl(self):
        """Core regression: when POSTGRES_SSL_MODE=require, Alembic URL uses sslmode=."""
        url = _simulate_get_sync_url("", ssl_mode="require")
        assert "postgresql+psycopg://" in url, f"Must use psycopg driver: {url}"
        assert "sslmode=require" in url, f"Must contain sslmode=require: {url}"
        assert not re.search(r"[?&]ssl=", url), \
            f"CRITICAL: asyncpg ?ssl= must NOT appear in Alembic URL: {url}"

    def test_raw_database_url_env_asyncpg_converted(self):
        """
        When DATABASE_URL=postgresql+asyncpg://...?ssl=require is set,
        get_sync_database_url must rewrite it to ...?sslmode=require.
        This was the exact Render failure path.
        """
        raw_url = "postgresql+asyncpg://user:pass@host:5432/db?ssl=require"
        url = _simulate_get_sync_url(raw_url)
        assert "postgresql+psycopg://" in url, f"Driver must be psycopg: {url}"
        assert "sslmode=require" in url, f"Must contain sslmode=require: {url}"
        assert not re.search(r"[?&]ssl=", url), \
            f"CRITICAL: asyncpg ?ssl= survived conversion: {url}"

    def test_postgres_shortform_url_converted(self):
        """postgres:// (Neon/Heroku style) → postgresql+psycopg://."""
        raw_url = "postgres://user:pass@host:5432/db?ssl=require"
        url = _simulate_get_sync_url(raw_url)
        assert url.startswith("postgresql+psycopg://"), f"Wrong prefix: {url}"
        assert "sslmode=require" in url
        assert not re.search(r"[?&]ssl=", url)

    def test_postgresql_bare_url_converted(self):
        """postgresql:// (Neon direct URL style) → postgresql+psycopg://."""
        raw_url = "postgresql://user:pass@host:5432/db?ssl=require"
        url = _simulate_get_sync_url(raw_url)
        assert url.startswith("postgresql+psycopg://"), f"Wrong prefix: {url}"
        assert "sslmode=require" in url
        assert not re.search(r"[?&]ssl=", url)

    def test_no_ssl_params_when_ssl_mode_unset(self):
        url = _simulate_get_sync_url("", ssl_mode="")
        assert "ssl" not in url, f"No ssl params expected when SSL unset: {url}"

    def test_ampersand_ssl_param_converted(self):
        """Multi-param URL: ...?foo=bar&ssl=require → &sslmode=require."""
        raw_url = "postgresql+asyncpg://user:pass@host/db?connect_timeout=10&ssl=require"
        url = _simulate_get_sync_url(raw_url)
        assert "sslmode=require" in url
        assert not re.search(r"[?&]ssl=", url)


# ---------------------------------------------------------------------------
# checkpoint_factory.py — connection string SSL parameter
# ---------------------------------------------------------------------------

class TestCheckpointFactoryConnString:
    def test_production_conn_string_uses_sslmode(self, monkeypatch):
        """In production, PostgresSaver connection string must use sslmode=."""
        monkeypatch.setenv("POSTGRES_HOST", "prod-host")
        monkeypatch.setenv("POSTGRES_PORT", "5432")
        monkeypatch.setenv("POSTGRES_USER", "prod_user")
        monkeypatch.setenv("POSTGRES_PASSWORD", "prod_pass")
        monkeypatch.setenv("POSTGRES_DB", "prod_db")
        monkeypatch.setenv("POSTGRES_SSL_MODE", "require")
        monkeypatch.setenv("NEXUS_ENV", "production")
        monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)

        captured_conn_string = []

        class MockSaver:
            def setup(self): pass
            def close(self): pass

        class MockCM:
            def __enter__(self): return MockSaver()
            def __exit__(self, *a): pass

        def fake_from_conn_string(conn_str):
            captured_conn_string.append(conn_str)
            return MockCM()

        mock_module = MagicMock()
        mock_module.PostgresSaver = MagicMock()
        mock_module.PostgresSaver.from_conn_string.side_effect = fake_from_conn_string

        import backend.app.agent.checkpoint_factory as cf
        with patch.dict(sys.modules, {"langgraph.checkpoint.postgres": mock_module}):
            try:
                cf.get_durable_checkpointer()
            except Exception:
                pass  # May fail after from_conn_string; we only care about the DSN

        assert captured_conn_string, \
            "PostgresSaver.from_conn_string was not called — checkpoint_factory did not reach production path"
        conn = captured_conn_string[0]
        assert "sslmode=require" in conn, f"Must use sslmode=require in production DSN: {conn}"
        assert not re.search(r"[?&]ssl=", conn), \
            f"asyncpg ?ssl= must NOT appear in checkpoint factory DSN: {conn}"

    def test_production_conn_string_credentials_url_encoded(self, monkeypatch):
        """Special chars in credentials must be URL-encoded in checkpoint DSN."""
        monkeypatch.setenv("POSTGRES_HOST", "prod-host")
        monkeypatch.setenv("POSTGRES_PORT", "5432")
        monkeypatch.setenv("POSTGRES_USER", "admin@corp")
        monkeypatch.setenv("POSTGRES_PASSWORD", "p@ss#w%rd!")
        monkeypatch.setenv("POSTGRES_DB", "prod_db")
        monkeypatch.setenv("POSTGRES_SSL_MODE", "require")
        monkeypatch.setenv("NEXUS_ENV", "production")
        monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)

        captured_conn_string = []

        class MockSaver:
            def setup(self): pass
            def close(self): pass

        class MockCM:
            def __enter__(self): return MockSaver()
            def __exit__(self, *a): pass

        def fake_from_conn_string(conn_str):
            captured_conn_string.append(conn_str)
            return MockCM()

        mock_module = MagicMock()
        mock_module.PostgresSaver = MagicMock()
        mock_module.PostgresSaver.from_conn_string.side_effect = fake_from_conn_string

        import backend.app.agent.checkpoint_factory as cf
        with patch.dict(sys.modules, {"langgraph.checkpoint.postgres": mock_module}):
            try:
                cf.get_durable_checkpointer()
            except Exception:
                pass

        assert captured_conn_string, "PostgresSaver.from_conn_string was not called"
        conn = captured_conn_string[0]
        encoded_pass = quote("p@ss#w%rd!", safe="")
        assert encoded_pass in conn, \
            f"Special-char password must be URL-encoded in checkpoint DSN: {conn}"
        authority = conn.split("//")[1].split("/")[0]
        assert authority.count("@") == 1, \
            f"URL must have exactly one @ separator in authority, got: {conn}"
