from contextlib import asynccontextmanager
import asyncio
import logging
from fastapi import FastAPI, status as http_status
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from backend.app.core.config import settings
from backend.app.core.rate_limiter import RateLimiterMiddleware
from backend.app.api.v1.router import api_router
from backend.app.db.session import init_db, engine as db_engine

# Enable application INFO logs without enabling HTTP client debug logs.
logging.getLogger("backend.app").setLevel(logging.INFO)
logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Enforce strict production configuration validation at boot
    try:
        settings.validate_production()
    except Exception as e:
        logger.error(f"[Nexus AI Security] Startup aborted due to configuration error: {e}")
        raise

    try:
        await init_db()
    except Exception as e:
        logger.warning(f"[Nexus AI] Database initialization deferred: {e}")

    # Upgrade the agent orchestrator to the production decision engine.
    # This runs only during real uvicorn startup, never during test imports.
    try:
        import backend.app.api.v1.agent as agent_module
        from backend.app.agent.langgraph_agent import NexusAgentOrchestrator
        from backend.app.agent.gemini_decision_adapter import GeminiDecisionAdapter
        from backend.app.agent.mock_adapter import DeterministicMockDecisionAdapter

        if settings.AI_PROVIDER == "gemini" and settings.GEMINI_API_KEY:
            engine = GeminiDecisionAdapter()
            engine_name = "GeminiDecisionAdapter"
        else:
            engine = DeterministicMockDecisionAdapter()
            engine_name = "DeterministicMockDecisionAdapter"

        agent_module.orchestrator = NexusAgentOrchestrator(engine=engine)
        logger.info(f"[Nexus AI] Agent orchestrator initialized with {engine_name}")
    except Exception as e:
        logger.warning(f"[Nexus AI] Agent orchestrator upgrade deferred: {e}")

    # Opt-in non-blocking Gemini startup diagnostic (never runs on /ready or /health)
    diagnostic_task = None
    if settings.GEMINI_DIAGNOSTICS_ENABLED:
        try:
            from backend.app.core.llm_provider import run_gemini_startup_diagnostic
            diagnostic_task = asyncio.create_task(asyncio.to_thread(run_gemini_startup_diagnostic))
        except Exception as e:
            logger.warning(f"[Nexus AI] Gemini startup diagnostic scheduling skipped: {e}")

    try:
        yield
    finally:
        if diagnostic_task and not diagnostic_task.done():
            diagnostic_task.cancel()
            try:
                await asyncio.gather(diagnostic_task, return_exceptions=True)
            except Exception:
                pass
        # Shutdown lifecycle: cleanly close durable checkpointer & SQLAlchemy engine connections
        try:
            from backend.app.agent.checkpoint_factory import close_durable_checkpointer
            close_durable_checkpointer()
        except Exception as e:
            logger.warning(f"[Nexus AI] Error during checkpointer shutdown: {e}")
        try:
            await db_engine.dispose()
        except Exception as e:
            logger.warning(f"[Nexus AI] Error during DB engine disposal: {e}")

app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description="Backend microservice for Nexus AI — Agentic Browser Copilot. Provides contextual synthesis, LangGraph agent orchestration, RAG pgvector retrieval, and Job Copilot intelligence.",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# Configure Rate Limiting Middleware
app.add_middleware(RateLimiterMiddleware)

# Configure CORS: In production, disallow wildcards when credentials are enabled
cors_origins = list(settings.CORS_ORIGINS)
if settings.is_production and "*" in cors_origins:
    cors_origins = [o for o in cors_origins if o != "*"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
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

# Readiness Probe Endpoint for Kubernetes / Cloud Platforms
@app.get("/ready", tags=["Health"])
async def readiness_check():
    """Readiness probe checking database connectivity and Redis."""
    db_status = "unknown"
    redis_status = "unknown"
    try:
        from backend.app.db.session import AsyncSessionLocal
        from sqlalchemy import text
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
        db_status = "healthy"
    except Exception as e:
        db_status = f"unhealthy: {str(e)}"

    try:
        import redis
        r_client = redis.Redis(
            host=settings.REDIS_HOST,
            port=settings.REDIS_PORT,
            password=settings.REDIS_PASSWORD or None,
            ssl=settings.REDIS_SSL,
            socket_connect_timeout=1.0,
        )
        pong = r_client.ping()
        redis_status = "healthy" if pong else "unresponsive"
    except Exception as e:
        redis_status = f"unhealthy: {str(e)}" if settings.is_production else "in-memory (fallback active)"

    is_ready = db_status == "healthy" and (not settings.is_production or redis_status == "healthy")
    if not is_ready:
        return JSONResponse(
            status_code=http_status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": "not_ready",
                "database": db_status,
                "redis": redis_status,
            },
        )
    return {
        "status": "ready",
        "database": db_status,
        "redis": redis_status,
    }


# Mount API v1
app.include_router(api_router, prefix=settings.API_V1_STR)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.app.main:app", host="0.0.0.0", port=8000, reload=True)
