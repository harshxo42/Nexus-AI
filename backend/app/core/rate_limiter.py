"""
Nexus AI — Rate Limiting Engine.

Supports:
- Redis-backed sliding window counter when Redis is online.
- Fast in-memory sliding window counter fallback when offline or in unit tests.
- Endpoint-specific limits (auth, context/ai, agent).
- Safe 429 Too Many Requests response with Retry-After header.
"""
import os
import time
import logging
from typing import Dict, List, Optional
from fastapi import Request, HTTPException, status
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from backend.app.core.config import settings

logger = logging.getLogger(__name__)

# Route Prefix -> Max requests per minute
RATE_LIMITS = {
    "/api/v1/auth/token": 20,
    "/api/v1/auth/authorize": 20,
    "/api/v1/context": 60,
    "/api/v1/agent": 120,
    "/api/v1/rag": 120,
}

# In-memory sliding window fallback: key -> List[timestamp]
IN_MEMORY_RATE_STORE: Dict[str, List[float]] = {}


class RateLimiterMiddleware(BaseHTTPMiddleware):
    """
    Applies per-IP and per-route rate limits.
    Utilizes Redis if available, or falls back gracefully to in-memory window.
    """

    def __init__(self, app, redis_client=None):
        super().__init__(app)
        self.redis_client = redis_client
        self._redis_checked = False

    def _get_redis(self):
        if not self._redis_checked and self.redis_client is None:
            try:
                import redis
                client = redis.Redis(
                    host=settings.REDIS_HOST,
                    port=settings.REDIS_PORT,
                    password=settings.REDIS_PASSWORD or None,
                    ssl=settings.REDIS_SSL,
                    socket_connect_timeout=0.5,
                )
                client.ping()
                self.redis_client = client
                logger.info("[Nexus AI RateLimiter] Connected to Redis for distributed rate limiting.")
            except Exception:
                self.redis_client = None
            self._redis_checked = True
        return self.redis_client

    async def dispatch(self, request: Request, call_next):
        # Skip health check, docs, or unit testing unless explicitly testing the rate limiter
        if os.getenv("PYTEST_CURRENT_TEST") and not getattr(settings, "TEST_FORCE_RATE_LIMIT", False):
            return await call_next(request)

        path = request.url.path
        if path in ("/health", "/docs", "/redoc", "/openapi.json"):
            return await call_next(request)

        # Match route limit
        limit = None
        for prefix, max_reqs in RATE_LIMITS.items():
            if path.startswith(prefix):
                limit = max_reqs
                break

        if limit is None:
            return await call_next(request)

        client_ip = request.client.host if request.client else "127.0.0.1"
        now = time.time()
        window_size = 60.0  # 1 minute

        # 1. Try Redis path
        r = self._get_redis()
        if r:
            try:
                key = f"rate:{client_ip}:{path}"
                current = r.incr(key)
                if current == 1:
                    r.expire(key, int(window_size))
                if current > limit:
                    return JSONResponse(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        content={"detail": "Too many requests. Please slow down and try again later."},
                        headers={"Retry-After": "60"},
                    )
                return await call_next(request)
            except Exception:
                # If Redis operation fails, fall back to in-memory check
                pass

        # 2. In-Memory fallback path
        key = f"{client_ip}:{path}"
        timestamps = IN_MEMORY_RATE_STORE.get(key, [])
        # Evict timestamps older than 60s
        recent_timestamps = [t for t in timestamps if now - t < window_size]

        if len(recent_timestamps) >= limit:
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={"detail": "Too many requests. Please slow down and try again later."},
                headers={"Retry-After": "60"},
            )

        recent_timestamps.append(now)
        IN_MEMORY_RATE_STORE[key] = recent_timestamps

        return await call_next(request)
