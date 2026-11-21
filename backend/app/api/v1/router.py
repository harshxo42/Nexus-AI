from fastapi import APIRouter
from backend.app.api.v1 import auth, context, agent, rag, jobs, tabs

api_router = APIRouter()

api_router.include_router(auth.router, prefix="/auth", tags=["Authentication & OAuth"])
api_router.include_router(context.router, prefix="/context", tags=["Contextual AI"])
api_router.include_router(agent.router, prefix="/agent", tags=["Agentic Automation"])
api_router.include_router(rag.router, prefix="/rag", tags=["RAG Memory"])
api_router.include_router(jobs.router, prefix="/jobs", tags=["Job Copilot"])
api_router.include_router(tabs.router, prefix="/tabs", tags=["Tab Productivity"])
