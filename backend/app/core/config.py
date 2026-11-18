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
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

    @property
    def DATABASE_URL(self) -> str:
        return f"postgresql+asyncpg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"

settings = Settings()
