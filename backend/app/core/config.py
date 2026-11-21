from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import List, Optional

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
    DECISION_ENGINE: str = "mock"  # 'mock' | 'jev' | 'langgraph'
    EMBEDDING_PROVIDER: str = "gemini"  # 'gemini' | 'mock'
    EMBEDDING_MODEL: str = "gemini-embedding-001"
    EMBEDDING_DIMENSION: int = 768
    RAG_SIMILARITY_THRESHOLD: float = 0.50
    RAG_DEFAULT_TOP_K: int = 4
    GEMINI_API_KEY: Optional[str] = None
    TYPESAFE_API_KEY: Optional[str] = None
    OPENAI_API_KEY: Optional[str] = None
    
    # PostgreSQL & pgvector
    POSTGRES_USER: str = "nexus_admin"
    POSTGRES_PASSWORD: str = "nexus_secure_pass"
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5432
    POSTGRES_DB: str = "nexus_db"
    
    # Redis
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379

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
    def DATABASE_URL(self) -> str:
        return f"postgresql+asyncpg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"

settings = Settings()
