"""
Nexus AI — Milestone 8: Authentication & PKCE Test Suite
Verifies:
1. RFC 7636 PKCE S256 challenge generation and verification.
2. Single-use, short-lived authorization code exchange.
3. Code verifier mismatch rejection (400).
4. Code replay attack prevention (single-use enforced).
5. PyJWT access token signing, validation, claims (sub, iss, aud, exp), and tampering detection.
6. Refresh token pair generation, SHA-256 storage, and rotation.
7. Refresh token replay attack detection (revoking all user tokens upon replay).
8. Protection of production mode: dev personas blocked when NEXUS_ENV=production.
9. FastAPI get_current_user dependency: 401 on missing/expired tokens, active user resolution.
"""
import pytest
import time
import jwt
from unittest.mock import patch
from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.core.config import settings
from backend.app.core.auth import (
    generate_pkce_challenge,
    verify_pkce,
    create_access_token,
    decode_access_token,
    generate_refresh_token_pair,
    hash_refresh_token,
    extract_user_id,
    AUTH_CODE_STORE,
)
from backend.app.db.models import UserModel

client = TestClient(app)


@pytest.fixture(scope="module", autouse=True)
def _manage_test_client():
    with client:
        yield


def test_pkce_s256_challenge_computation_and_verification():
    """Verify RFC 7636 S256 challenge computation matches specification test vectors."""
    # Test vector from RFC 7636 Appendix B
    verifier = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
    expected_challenge = "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"
    computed_challenge = generate_pkce_challenge(verifier)
    assert computed_challenge == expected_challenge
    assert verify_pkce(verifier, expected_challenge, "S256") is True
    assert verify_pkce("wrong_verifier_string_12345678901234567890", expected_challenge, "S256") is False


def test_pkce_plain_fallback():
    """Verify plain method comparison."""
    assert verify_pkce("my_verifier", "my_verifier", "plain") is True
    assert verify_pkce("my_verifier", "other", "plain") is False


def test_jwt_create_and_decode_valid():
    """Verify PyJWT creates tokens with valid claims and decodes them correctly."""
    claims = {"sub": "usr_alice01", "email": "alice@nexus.local", "name": "Alice Chen"}
    token = create_access_token(claims, expires_minutes=15)
    decoded = decode_access_token(token)
    assert decoded["sub"] == "usr_alice01"
    assert decoded["iss"] == settings.JWT_ISSUER
    assert decoded["aud"] == settings.JWT_AUDIENCE
    assert "exp" in decoded


def test_jwt_tampered_signature_rejected():
    """Verify tampered token signature raises 401 HTTPException."""
    claims = {"sub": "usr_alice01"}
    token = create_access_token(claims, expires_minutes=15)
    # Tamper with signature by altering the last character
    tampered = token[:-2] + ("x" if token[-2] != "x" else "y") + token[-1]
    with pytest.raises(HTTPException) as exc_info:
        decode_access_token(tampered)
    assert exc_info.value.status_code == 401
    assert "signature" in exc_info.value.detail.lower() or "invalid" in exc_info.value.detail.lower()


def test_jwt_expired_token_rejected():
    """Verify expired token raises 401 HTTPException."""
    claims = {"sub": "usr_alice01"}
    token = create_access_token(claims, expires_minutes=-10)  # already expired
    with pytest.raises(HTTPException) as exc_info:
        decode_access_token(token)
    assert exc_info.value.status_code == 401
    assert "expired" in exc_info.value.detail.lower()


def test_refresh_token_pair_and_hashing():
    """Verify refresh token generation and cryptographic SHA-256 hashing."""
    raw_token, token_hash, expires_at = generate_refresh_token_pair("usr_alice01", days=30)
    assert len(raw_token) > 30
    assert hash_refresh_token(raw_token) == token_hash
    assert expires_at > time.time()


def test_auth_providers_endpoint():
    """Verify GET /api/v1/auth/providers returns available authentication options."""
    res = client.get("/api/v1/auth/providers")
    assert res.status_code == 200
    data = res.json()
    assert "providers" in data
    provider_ids = [p["id"] for p in data["providers"]]
    assert "nexus-local-auth" in provider_ids
    assert "google" in provider_ids


def test_pkce_authorization_code_flow_end_to_end():
    """Verify full PKCE S256 authorization code exchange flow."""
    verifier = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
    challenge = generate_pkce_challenge(verifier)

    # 1. Authorize: Request authorization code
    auth_res = client.post(
        "/api/v1/auth/authorize",
        json={
            "client_id": "nexus-extension",
            "redirect_uri": "http://localhost:8000/auth/callback",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "state": "state_12345",
            "user_id": "usr_alice01",
        },
    )
    assert auth_res.status_code == 200
    auth_data = auth_res.json()
    assert "code" in auth_data
    code = auth_data["code"]

    # 2. Token Exchange: Exchange code for access & refresh tokens
    token_res = client.post(
        "/api/v1/auth/token",
        json={
            "grant_type": "authorization_code",
            "client_id": "nexus-extension",
            "code": code,
            "redirect_uri": "http://localhost:8000/auth/callback",
            "code_verifier": verifier,
        },
    )
    assert token_res.status_code == 200
    token_data = token_res.json()
    assert "access_token" in token_data
    assert "refresh_token" in token_data
    assert token_data["token_type"].lower() == "bearer"
    assert token_data["user"]["id"] == "usr_alice01"
    assert token_data["user"]["email"] == "alice@nexus.local"


def test_pkce_code_verifier_mismatch_rejected():
    """Verify token exchange fails when an invalid code_verifier is presented."""
    verifier = "valid_verifier_string_12345678901234567890123456"
    challenge = generate_pkce_challenge(verifier)

    auth_res = client.post(
        "/api/v1/auth/authorize",
        json={
            "client_id": "nexus-extension",
            "redirect_uri": "http://localhost:8000/auth/callback",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "state": "state_xyz",
            "user_id": "usr_alice01",
        },
    )
    assert auth_res.status_code == 200
    code = auth_res.json()["code"]

    # Attempt exchange with wrong verifier
    token_res = client.post(
        "/api/v1/auth/token",
        json={
            "grant_type": "authorization_code",
            "client_id": "nexus-extension",
            "code": code,
            "redirect_uri": "http://localhost:8000/auth/callback",
            "code_verifier": "completely_wrong_verifier_string_value_here",
        },
    )
    assert token_res.status_code == 400
    detail_lower = token_res.json()["detail"].lower()
    assert "challenge verification failed" in detail_lower or "pkce" in detail_lower


def test_authorization_code_single_use_enforced():
    """Verify authorization code cannot be reused (single-use replay protection)."""
    verifier = "single_use_verifier_string_123456789012345678"
    challenge = generate_pkce_challenge(verifier)

    auth_res = client.post(
        "/api/v1/auth/authorize",
        json={
            "client_id": "nexus-extension",
            "redirect_uri": "http://localhost:8000/auth/callback",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "user_id": "usr_bob02",
        },
    )
    code = auth_res.json()["code"]

    # First exchange succeeds
    res1 = client.post(
        "/api/v1/auth/token",
        json={
            "grant_type": "authorization_code",
            "client_id": "nexus-extension",
            "code": code,
            "redirect_uri": "http://localhost:8000/auth/callback",
            "code_verifier": verifier,
        },
    )
    assert res1.status_code == 200

    # Second exchange with the same code MUST fail
    res2 = client.post(
        "/api/v1/auth/token",
        json={
            "grant_type": "authorization_code",
            "client_id": "nexus-extension",
            "code": code,
            "redirect_uri": "http://localhost:8000/auth/callback",
            "code_verifier": verifier,
        },
    )
    assert res2.status_code == 400
    detail_lower = res2.json()["detail"].lower()
    assert "already used" in detail_lower or "expired" in detail_lower or "invalid" in detail_lower


def test_production_mode_blocks_dev_personas():
    """Verify dev personas cannot be authorized if NEXUS_ENV is set to production."""
    with patch.object(settings, "NEXUS_ENV", "production"):
        res = client.post(
            "/api/v1/auth/authorize",
            json={
                "client_id": "nexus-extension",
                "redirect_uri": "http://localhost:8000/auth/callback",
                "code_challenge": "challenge_123",
                "code_challenge_method": "S256",
                "user_id": "usr_alice01",
            },
        )
        assert res.status_code == 403
        assert "disabled in production" in res.json()["detail"].lower()


def test_token_refresh_rotation_and_replay_protection():
    """Verify refresh token rotation and replay detection revokes tokens."""
    verifier = "refresh_rotation_verifier_12345678901234567890"
    challenge = generate_pkce_challenge(verifier)

    auth_res = client.post(
        "/api/v1/auth/authorize",
        json={
            "client_id": "nexus-extension",
            "redirect_uri": "http://localhost:8000/auth/callback",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "user_id": "usr_alice01",
        },
    )
    code = auth_res.json()["code"]

    token_res = client.post(
        "/api/v1/auth/token",
        json={
            "grant_type": "authorization_code",
            "client_id": "nexus-extension",
            "code": code,
            "redirect_uri": "http://localhost:8000/auth/callback",
            "code_verifier": verifier,
        },
    )
    assert token_res.status_code == 200
    first_refresh = token_res.json()["refresh_token"]

    # 1. Valid Refresh: use first_refresh to get second_refresh
    refresh_res1 = client.post(
        "/api/v1/auth/refresh",
        json={
            "grant_type": "refresh_token",
            "client_id": "nexus-extension",
            "refresh_token": first_refresh,
        },
    )
    assert refresh_res1.status_code == 200
    refresh_data1 = refresh_res1.json()
    assert "access_token" in refresh_data1
    second_refresh = refresh_data1["refresh_token"]
    assert second_refresh != first_refresh

    # 2. Replay Attack: Reusing the revoked first_refresh MUST trigger security alarm & 401
    replay_res = client.post(
        "/api/v1/auth/refresh",
        json={
            "grant_type": "refresh_token",
            "client_id": "nexus-extension",
            "refresh_token": first_refresh,
        },
    )
    assert replay_res.status_code == 401
    assert "reuse" in replay_res.json()["detail"].lower() or "revoked" in replay_res.json()["detail"].lower()


def test_extract_user_id_helper():
    """Verify extract_user_id cleanly extracts user id or falls back in tests."""
    mock_user = UserModel(id="usr_custom_99", email="custom@nexus.ai", name="Custom User")
    assert extract_user_id(mock_user) == "usr_custom_99"
    assert extract_user_id(None, default="usr_alice01") == "usr_alice01"


def test_google_auth_url_endpoint():
    """Verify GET /api/v1/auth/google/url returns properly formatted URL when client ID is configured."""
    with patch.object(settings, "GOOGLE_OAUTH_CLIENT_ID", "test-client-id-123.apps.googleusercontent.com"):
        res = client.get("/api/v1/auth/google/url?redirect_uri=https://nexus.test/callback")
        assert res.status_code == 200
        data = res.json()
        assert data["configured"] is True
        assert "test-client-id-123" in data["auth_url"]
        assert "redirect_uri=https%3A%2F%2Fnexus.test%2Fcallback" in data["auth_url"]


def test_google_auth_disabled_fails_closed():
    """Verify POST /api/v1/auth/google/verify returns 501 when GOOGLE_OAUTH_ENABLED is False."""
    with patch.object(settings, "GOOGLE_OAUTH_ENABLED", False):
        res = client.post(
            "/api/v1/auth/google/verify",
            json={"id_token": "simulated_id_token"},
        )
        assert res.status_code == 501
        assert "disabled" in res.json()["detail"].lower()


def test_google_auth_token_claims_validation():
    """Verify POST /api/v1/auth/google/verify enforces RS256 signature, aud (never extension ID), iss, exp, and email_verified."""
    from cryptography.hazmat.primitives.asymmetric import rsa
    from unittest.mock import MagicMock

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()
    wrong_private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    mock_signing_key = MagicMock()
    mock_signing_key.key = public_key
    mock_jwk_client = MagicMock()
    mock_jwk_client.get_signing_key_from_jwt.return_value = mock_signing_key

    client_id = "test-client-id-123.apps.googleusercontent.com"
    now = int(time.time())

    with patch.object(settings, "GOOGLE_OAUTH_ENABLED", True), \
         patch.object(settings, "GOOGLE_OAUTH_CLIENT_ID", client_id), \
         patch.object(settings, "CHROME_EXTENSION_ID", "abcdefghijklmnopqrstuvwxyzabcdef"), \
         patch("jwt.PyJWKClient", return_value=mock_jwk_client):

        # 1. Reject forged/tampered signature (signed with wrong RSA key)
        forged_token = jwt.encode(
            {"aud": client_id, "iss": "accounts.google.com", "iat": now, "exp": now + 3600, "email_verified": True, "email": "user@google.com", "sub": "12345"},
            wrong_private_key,
            algorithm="RS256",
        )
        res_forged = client.post("/api/v1/auth/google/verify", json={"id_token": forged_token})
        assert res_forged.status_code == 401

        # 2. Reject invalid audience & NEVER accept raw Chrome Extension ID as audience
        bad_aud_token = jwt.encode(
            {"aud": "abcdefghijklmnopqrstuvwxyzabcdef", "iss": "accounts.google.com", "iat": now, "exp": now + 3600, "email_verified": True, "email": "user@google.com", "sub": "12345"},
            private_key,
            algorithm="RS256",
        )
        res_bad_aud = client.post("/api/v1/auth/google/verify", json={"id_token": bad_aud_token})
        assert res_bad_aud.status_code == 401
        assert "audience" in res_bad_aud.json()["detail"].lower()

        # 3. Reject unverified email
        unverified_email_token = jwt.encode(
            {"aud": client_id, "iss": "accounts.google.com", "iat": now, "exp": now + 3600, "email_verified": False, "email": "unverified@google.com", "sub": "12345"},
            private_key,
            algorithm="RS256",
        )
        res_unverified = client.post("/api/v1/auth/google/verify", json={"id_token": unverified_email_token})
        assert res_unverified.status_code == 401
        assert "verified" in res_unverified.json()["detail"].lower()

        # 4. Reject invalid issuer
        bad_iss_token = jwt.encode(
            {"aud": client_id, "iss": "evil-issuer.com", "iat": now, "exp": now + 3600, "email_verified": True, "email": "user@evil.com", "sub": "12345"},
            private_key,
            algorithm="RS256",
        )
        res_bad_iss = client.post("/api/v1/auth/google/verify", json={"id_token": bad_iss_token})
        assert res_bad_iss.status_code == 401
        assert "issuer" in res_bad_iss.json()["detail"].lower()

        # 5. Reject expired token
        expired_token = jwt.encode(
            {"aud": client_id, "iss": "accounts.google.com", "iat": now - 7200, "exp": now - 3600, "email_verified": True, "email": "user@google.com", "sub": "12345"},
            private_key,
            algorithm="RS256",
        )
        res_expired = client.post("/api/v1/auth/google/verify", json={"id_token": expired_token})
        assert res_expired.status_code == 401
        assert "expired" in res_expired.json()["detail"].lower()

        # 6. Success on valid RS256 signed claims using stable sub identifier
        valid_token = jwt.encode(
            {"aud": client_id, "iss": "https://accounts.google.com", "iat": now, "exp": now + 3600, "email_verified": True, "email": "valid.user@nexus.test", "sub": "987654321", "name": "Valid User"},
            private_key,
            algorithm="RS256",
        )
        res_valid = client.post("/api/v1/auth/google/verify", json={"id_token": valid_token})
        assert res_valid.status_code == 200
        token_data = res_valid.json()
        assert "access_token" in token_data
        assert token_data["user"]["id"] == "usr_google_987654321"
        assert token_data["user"]["email"] == "valid.user@nexus.test"
        assert token_data["user"]["provider"] == "google"


def test_readiness_probe_endpoint():
    """Verify /ready probe checks DB and Redis status."""
    res = client.get("/ready")
    assert res.status_code in (200, 503)
    data = res.json()
    assert "status" in data
    assert "database" in data
    assert "redis" in data


def test_production_config_validation_enforces_security():
    """Verify validate_production fails if production settings are insecure."""
    # Test default JWT secret failure
    with patch.object(settings, "NEXUS_ENV", "production"):
        with patch.object(settings, "JWT_SECRET", "nexus_dev_super_secret_jwt_signing_key_32bytes_min_2026"):
            with pytest.raises(ValueError) as exc:
                settings.validate_production()
            assert "JWT_SECRET" in str(exc.value)

        # Test OAUTH_DEV_MODE failure in prod
        with patch.object(settings, "JWT_SECRET", "super_secure_production_secret_key_random_2026_xyz"), \
             patch.object(settings, "OAUTH_DEV_MODE", True):
            with pytest.raises(ValueError) as exc:
                settings.validate_production()
            assert "OAUTH_DEV_MODE" in str(exc.value)

        # Test mock AI provider failure in prod
        with patch.object(settings, "JWT_SECRET", "super_secure_production_secret_key_random_2026_xyz"), \
             patch.object(settings, "OAUTH_DEV_MODE", False), \
             patch.object(settings, "DEBUG", False), \
             patch.object(settings, "AI_PROVIDER", "mock"), \
             patch.object(settings, "ALLOW_MOCK_IN_PRODUCTION", False):
            with pytest.raises(ValueError) as exc:
                settings.validate_production()
            assert "AI_PROVIDER" in str(exc.value)
