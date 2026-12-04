from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import List, Optional
from urllib.parse import quote

class Settings(BaseSettings):
    PROJECT_NAME: str = "Nexus AI — Agentic Browser Copilot Backend"
    VERSION: str = "0.1.0"
    API_V1_STR: str = "/api/v1"
    
    # Environment
    NEXUS_ENV: str = "development"
    DEBUG: bool = True
    
    # CORS
    CORS_ORIGINS: List[str] = [
        "http://localhost:5173",
        "http://localhost:3000",
        "chrome-extension://*",
    ]
    
    # AI Providers & Engines
    AI_PROVIDER: str = "mock"  # 'mock' | 'gemini' | 'openai'
    DECISION_ENGINE: str = "mock"  # 'mock' | 'gemini' | 'jev' | 'jev-mock'
    EMBEDDING_PROVIDER: str = "gemini"  # 'gemini' | 'mock'
    EMBEDDING_MODEL: str = "gemini-embedding-001"
    EMBEDDING_DIMENSION: int = 768
    RAG_SIMILARITY_THRESHOLD: float = 0.50
    RAG_DEFAULT_TOP_K: int = 4
    GEMINI_API_KEY: Optional[str] = None
    GEMINI_DIAGNOSTICS_ENABLED: bool = False
    TYPESAFE_API_KEY: Optional[str] = None
    OPENAI_API_KEY: Optional[str] = None
    
    # PostgreSQL & pgvector
    POSTGRES_USER: str = "nexus_admin"
    POSTGRES_PASSWORD: str = "nexus_secure_pass"
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5432
    POSTGRES_DB: str = "nexus_db"
    POSTGRES_SSL_MODE: Optional[str] = None  # 'require', 'verify-ca', 'verify-full', or None
    
    # Redis
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_PASSWORD: Optional[str] = None
    REDIS_SSL: bool = False

    # Chrome Extension
    CHROME_EXTENSION_ID: Optional[str] = None

    # Production overrides
    ALLOW_MOCK_IN_PRODUCTION: bool = False

    # Authentication & JWT
    JWT_SECRET: str = "nexus_dev_super_secret_jwt_signing_key_32bytes_min_2026"
    JWT_ALGORITHM: str = "HS256"
    JWT_ISSUER: str = "nexus-auth-service"
    JWT_AUDIENCE: str = "nexus-browser-extension"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30
    OAUTH_DEV_MODE: bool = True  # Enabled ONLY for development & testing; fails closed in production
    GOOGLE_OAUTH_CLIENT_ID: Optional[str] = None
    GOOGLE_OAUTH_CLIENT_SECRET: Optional[str] = None
    GOOGLE_OAUTH_ENABLED: bool = False  # Keep explicitly disabled until live Google credentials verified
    TEST_FORCE_RATE_LIMIT: bool = False
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

    @property
    def is_production(self) -> bool:
        return self.NEXUS_ENV.lower() == "production"

    @property
    def is_testing(self) -> bool:
        import os
        import sys
        return (
            self.NEXUS_ENV.lower() == "testing"
            or os.getenv("NEXUS_TESTING") == "1"
            or bool(os.getenv("PYTEST_CURRENT_TEST"))
            or "pytest" in sys.modules
        )

    @property
    def is_development(self) -> bool:
        return not self.is_production and not self.is_testing

    @property
    def DATABASE_URL(self) -> str:
        """asyncpg URL for SQLAlchemy async engine. Uses ?ssl= (asyncpg-specific)."""
        user = quote(self.POSTGRES_USER, safe="")
        password = quote(self.POSTGRES_PASSWORD, safe="")
        base = f"postgresql+asyncpg://{user}:{password}@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        if self.POSTGRES_SSL_MODE:
            base += f"?ssl={self.POSTGRES_SSL_MODE}"
        return base

    @property
    def PSYCOPG_DATABASE_URL(self) -> str:
        """psycopg3 URL for Alembic (sync) migrations. Uses ?sslmode= (psycopg3-compatible)."""
        user = quote(self.POSTGRES_USER, safe="")
        password = quote(self.POSTGRES_PASSWORD, safe="")
        base = f"postgresql+psycopg://{user}:{password}@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        if self.POSTGRES_SSL_MODE:
            base += f"?sslmode={self.POSTGRES_SSL_MODE}"
        return base

    @property
    def PSYCOPG_RAW_DSN(self) -> str:
        """Raw psycopg3 DSN for LangGraph PostgresSaver. Uses ?sslmode= (psycopg3-compatible)."""
        user = quote(self.POSTGRES_USER, safe="")
        password = quote(self.POSTGRES_PASSWORD, safe="")
        base = f"postgresql://{user}:{password}@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        if self.POSTGRES_SSL_MODE:
            base += f"?sslmode={self.POSTGRES_SSL_MODE}"
        return base

    def validate_production(self) -> None:
        """
        Production Readiness Guard:
        Validates required configuration before allowing production startup.
        Fails fast if critical secrets or production services are misconfigured.
        """
        if not self.is_production:
            return

        # 1. Reject default dev JWT secret
        if self.JWT_SECRET == "nexus_dev_super_secret_jwt_signing_key_32bytes_min_2026":
            raise ValueError(
                "[Nexus AI Security] Critical: Default development JWT_SECRET cannot be used in production. "
                "Configure a secure, random 256-bit secret via JWT_SECRET environment variable."
            )

        # 2. Enforce OAUTH_DEV_MODE=False in production
        if self.OAUTH_DEV_MODE:
            raise ValueError(
                "[Nexus AI Security] Critical: OAUTH_DEV_MODE must be False in production to prevent dev persona bypass."
            )

        # 3. Enforce DEBUG=False
        if self.DEBUG:
            raise ValueError(
                "[Nexus AI Security] Critical: DEBUG must be False in production."
            )

        # 4. Enforce non-mock AI Provider and required API keys unless explicitly overridden
        if self.AI_PROVIDER == "mock" and not self.ALLOW_MOCK_IN_PRODUCTION:
            raise ValueError(
                "[Nexus AI Security] Production error: AI_PROVIDER is set to 'mock'. "
                "Production requires a live AI provider (e.g. 'gemini'). "
                "Set ALLOW_MOCK_IN_PRODUCTION=True only if staging mock testing is intended."
            )

        if self.AI_PROVIDER == "gemini" and not (self.GEMINI_API_KEY and self.GEMINI_API_KEY.strip()):
            raise ValueError(
                "[Nexus AI Security] Production error: AI_PROVIDER is 'gemini' but GEMINI_API_KEY is missing."
            )

        if self.AI_PROVIDER == "openai" and not (self.OPENAI_API_KEY and self.OPENAI_API_KEY.strip()):
            raise ValueError(
                "[Nexus AI Security] Production error: AI_PROVIDER is 'openai' but OPENAI_API_KEY is missing."
            )

        if self.DECISION_ENGINE in ("mock", "jev-mock") and not self.ALLOW_MOCK_IN_PRODUCTION:
            raise ValueError(
                f"[Nexus AI Security] Production error: DECISION_ENGINE='{self.DECISION_ENGINE}' is disabled in production."
            )

        if self.DECISION_ENGINE == "jev" and not (self.TYPESAFE_API_KEY and self.TYPESAFE_API_KEY.strip()):
            raise ValueError(
                "[Nexus AI Security] Production error: DECISION_ENGINE='jev' requires TYPESAFE_API_KEY."
            )

        if self.DECISION_ENGINE == "gemini" and not (self.GEMINI_API_KEY and self.GEMINI_API_KEY.strip()):
            raise ValueError(
                "[Nexus AI Security] Production error: DECISION_ENGINE='gemini' requires GEMINI_API_KEY."
            )

        # 5. Ensure PostgreSQL host is configured
        if not self.POSTGRES_HOST:
            raise ValueError(
                "[Nexus AI Security] Production error: POSTGRES_HOST is not configured."
            )

        # 6. Ensure Redis host is configured
        if not self.REDIS_HOST:
            raise ValueError(
                "[Nexus AI Security] Production error: REDIS_HOST is not configured."
            )

settings = Settings()
