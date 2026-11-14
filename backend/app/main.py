from contextlib import asynccontextmanager
import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from backend.app.core.config import settings
from backend.app.api.v1.router import api_router
from backend.app.db.session import init_db

logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        await init_db()
    except Exception as e:
        logger.warning(f"[Nexus AI] Database initialization deferred: {e}")
    yield

app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description="Backend microservice for Nexus AI — Agentic Browser Copilot. Provides contextual synthesis, LangGraph agent orchestration, RAG pgvector retrieval, and Job Copilot intelligence.",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# Configure CORS for Extension and Web dashboards
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allows chrome-extension:// origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Health Check Endpoint
@app.get("/health", tags=["Health"])
def health_check():
    return {
        "status": "online",
        "service": settings.PROJECT_NAME,
        "version": settings.VERSION,
        "environment": settings.NEXUS_ENV,
        "ai_provider": settings.AI_PROVIDER,
        "decision_engine": settings.DECISION_ENGINE,
        "api_keys_present": {
            "gemini": bool(settings.GEMINI_API_KEY and settings.GEMINI_API_KEY.strip()),
            "typesafe": bool(settings.TYPESAFE_API_KEY and settings.TYPESAFE_API_KEY.strip()),
            "openai": bool(settings.OPENAI_API_KEY and settings.OPENAI_API_KEY.strip()),
        },
    }

# Mount API v1
app.include_router(api_router, prefix=settings.API_V1_STR)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.app.main:app", host="0.0.0.0", port=8000, reload=True)
