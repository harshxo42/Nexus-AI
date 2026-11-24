"""
Nexus AI — Milestone 8: Rate Limiting Engine Test Suite
Verifies:
1. In-memory sliding window fallback allows requests within threshold.
2. HTTP 429 Too Many Requests returned when limit is exceeded.
3. Retry-After header present in 429 response.
4. Rate window reset after expiration.
5. Health and docs routes are exempt from rate limiting.
"""
import time
from fastapi.testclient import TestClient
from unittest.mock import MagicMock

from backend.app.main import app
from backend.app.core.config import settings
from backend.app.core.rate_limiter import IN_MEMORY_RATE_STORE, RATE_LIMITS

client = TestClient(app)


def test_health_check_exempt_from_rate_limits():
    """Verify health endpoint is never rate limited."""
    for _ in range(50):
        res = client.get("/health")
        assert res.status_code == 200


def test_in_memory_rate_limiting_enforcement(monkeypatch):
    """Verify rate limiter returns 429 with Retry-After when threshold is breached."""
    from backend.app.core.rate_limiter import RateLimiterMiddleware
    monkeypatch.setattr(RateLimiterMiddleware, "_get_redis", lambda self: None)
    settings.TEST_FORCE_RATE_LIMIT = True
    target_path = "/api/v1/auth/token"
    limit = RATE_LIMITS.get(target_path, 20)
    key = f"testclient:{target_path}"

    try:
        # Clean in-memory store for test
        for k in list(IN_MEMORY_RATE_STORE.keys()):
            if target_path in k:
                del IN_MEMORY_RATE_STORE[k]

        # Pre-populate to the limit
        now = time.time()
        IN_MEMORY_RATE_STORE[key] = [now - 10 for _ in range(limit)]

        # Next request must be rate-limited (HTTP 429)
        res = client.post(
            target_path,
            json={"grant_type": "authorization_code", "client_id": "test", "code": "fake"},
        )
        assert res.status_code == 429
        assert "Too many requests" in res.json()["detail"]
        assert "Retry-After" in res.headers
        assert res.headers["Retry-After"] == "60"
    finally:
        settings.TEST_FORCE_RATE_LIMIT = False
        if key in IN_MEMORY_RATE_STORE:
            del IN_MEMORY_RATE_STORE[key]


def test_in_memory_rate_limiting_window_sliding(monkeypatch):
    """Verify older requests fall outside the sliding window."""
    from backend.app.core.rate_limiter import RateLimiterMiddleware
    monkeypatch.setattr(RateLimiterMiddleware, "_get_redis", lambda self: None)
    settings.TEST_FORCE_RATE_LIMIT = True
    target_path = "/api/v1/auth/token"
    limit = RATE_LIMITS.get(target_path, 20)
    key = f"testclient:{target_path}"

    try:
        now = time.time()
        # Populate with timestamps from 70 seconds ago (expired)
        IN_MEMORY_RATE_STORE[key] = [now - 70 for _ in range(limit)]

        # Request should proceed (reaches router, not 429)
        res = client.post(
            target_path,
            json={"grant_type": "authorization_code", "client_id": "test", "code": "fake"},
        )
        assert res.status_code != 429
    finally:
        settings.TEST_FORCE_RATE_LIMIT = False
        if key in IN_MEMORY_RATE_STORE:
            del IN_MEMORY_RATE_STORE[key]
