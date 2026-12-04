import time
from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.core.config import settings
from backend.app.core.rate_limiter import IN_MEMORY_RATE_STORE, RATE_LIMITS

client = TestClient(app)


def test_health_check_exempt_from_rate_limits():
    """Verify /health endpoint is never rate limited even under burst load."""
    for _ in range(30):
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


def test_rate_limit_persists_across_token_rotation(monkeypatch):
    """Rotating JWT access tokens for the same user sub must share the same rate-limit bucket."""
    from backend.app.core.rate_limiter import RateLimiterMiddleware
    from backend.app.core.auth import create_access_token

    monkeypatch.setattr(RateLimiterMiddleware, "_get_redis", lambda self: None)
    settings.TEST_FORCE_RATE_LIMIT = True
    target_path = "/api/v1/jobs/resumes"
    limit = RATE_LIMITS["/api/v1/jobs"]
    user_key = f"user:user-rot-1:{target_path}"

    tok1 = create_access_token(user_id="user-rot-1", email="rot@example.com", name="Token One")
    tok2 = create_access_token(user_id="user-rot-1", email="rot@example.com", name="Token Two")
    assert tok1 != tok2  # Distinct rotated JWTs sharing the same sub

    try:
        IN_MEMORY_RATE_STORE.pop(user_key, None)
        now = time.time()
        IN_MEMORY_RATE_STORE[user_key] = [now - 5 for _ in range(limit)]
        res = client.get(target_path, headers={"Authorization": f"Bearer {tok2}"})
        assert res.status_code == 429
    finally:
        settings.TEST_FORCE_RATE_LIMIT = False
        IN_MEMORY_RATE_STORE.pop(user_key, None)


def test_rate_limit_forged_token_cannot_bypass_ip_bucket(monkeypatch):
    """Invalid/forged JWTs must fall back to client_ip and cannot bypass rate limits."""
    from backend.app.core.rate_limiter import RateLimiterMiddleware

    monkeypatch.setattr(RateLimiterMiddleware, "_get_redis", lambda self: None)
    settings.TEST_FORCE_RATE_LIMIT = True
    target_path = "/api/v1/jobs/resumes"
    limit = RATE_LIMITS["/api/v1/jobs"]
    ip_key = f"testclient:{target_path}"

    try:
        IN_MEMORY_RATE_STORE.pop(ip_key, None)
        now = time.time()
        IN_MEMORY_RATE_STORE[ip_key] = [now - 5 for _ in range(limit)]
        res = client.get(target_path, headers={"Authorization": "Bearer forged.jwt.token.value"})
        assert res.status_code == 429
    finally:
        settings.TEST_FORCE_RATE_LIMIT = False
        IN_MEMORY_RATE_STORE.pop(ip_key, None)


def test_rate_limit_user_isolation_same_ip(monkeypatch):
    """Different authenticated users on the same client IP must have independent buckets."""
    from backend.app.core.rate_limiter import RateLimiterMiddleware
    from backend.app.core.auth import create_access_token

    monkeypatch.setattr(RateLimiterMiddleware, "_get_redis", lambda self: None)
    settings.TEST_FORCE_RATE_LIMIT = True
    target_path = "/api/v1/jobs/resumes"
    limit = RATE_LIMITS["/api/v1/jobs"]
    key_u1 = f"user:iso-u1:{target_path}"
    key_u2 = f"user:iso-u2:{target_path}"

    tok_u2 = create_access_token(user_id="iso-u2", email="u2@example.com")
    try:
        IN_MEMORY_RATE_STORE[key_u1] = [time.time() - 5 for _ in range(limit)]
        IN_MEMORY_RATE_STORE.pop(key_u2, None)
        res = client.get(target_path, headers={"Authorization": f"Bearer {tok_u2}"})
        assert res.status_code != 429
    finally:
        settings.TEST_FORCE_RATE_LIMIT = False
        IN_MEMORY_RATE_STORE.pop(key_u1, None)
        IN_MEMORY_RATE_STORE.pop(key_u2, None)


def test_rate_limit_redis_failure_falls_back_to_memory(monkeypatch):
    """If Redis errors mid-request, RateLimiterMiddleware falls back to in-memory and enforces 429."""
    from backend.app.core.rate_limiter import RateLimiterMiddleware

    class BrokenRedis:
        def incr(self, key):
            raise ConnectionError("Redis connection lost")

    monkeypatch.setattr(RateLimiterMiddleware, "_get_redis", lambda self: BrokenRedis())
    settings.TEST_FORCE_RATE_LIMIT = True
    target_path = "/api/v1/auth/token"
    limit = RATE_LIMITS[target_path]
    ip_key = f"testclient:{target_path}"

    try:
        IN_MEMORY_RATE_STORE[ip_key] = [time.time() - 5 for _ in range(limit)]
        res = client.post(target_path, json={"grant_type": "authorization_code", "client_id": "t", "code": "x"})
        assert res.status_code == 429
    finally:
        settings.TEST_FORCE_RATE_LIMIT = False
        IN_MEMORY_RATE_STORE.pop(ip_key, None)
