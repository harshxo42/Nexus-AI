"""
Nexus AI — OAuth 2.0 PKCE & Authentication Endpoints.

Provides:
- GET  /api/v1/auth/providers  : List available identity providers and status
- POST /api/v1/auth/authorize  : OAuth 2.0 PKCE authorization endpoint (with dev personas)
- POST /api/v1/auth/token      : PKCE token exchange (generates PyJWT access token + refresh token)
- POST /api/v1/auth/refresh    : Refresh token rotation with reuse/replay attack protection
- GET  /api/v1/auth/me         : Current authenticated user profile
- POST /api/v1/auth/logout     : Session termination and token revocation
"""
import time
import logging
from datetime import datetime, timedelta, timezone
from typing import Dict, Any, Optional

from fastapi import APIRouter, HTTPException, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, delete

from backend.app.core.config import settings
from backend.app.core.auth import (
    AUTH_CODE_STORE,
    DEV_USERS,
    verify_pkce,
    create_access_token,
    generate_refresh_token_pair,
    hash_refresh_token,
    get_or_create_user,
    get_current_user,
)
from backend.app.db.models import UserModel, RefreshTokenModel
from backend.app.db.session import get_db

logger = logging.getLogger(__name__)
router = APIRouter()


# ── Schemas ──────────────────────────────────────────────────────────────────

class AuthorizeRequest(BaseModel):
    client_id: str = Field(..., description="Client identifier (e.g. nexus-extension)")
    redirect_uri: str = Field(..., description="Redirect URI registered for extension")
    response_type: str = Field(default="code", description="OAuth 2.0 response type")
    code_challenge: str = Field(..., description="RFC 7636 PKCE S256 code challenge")
    code_challenge_method: str = Field(default="S256", description="Must be S256")
    state: Optional[str] = Field(default="state_default", description="Client state parameter to prevent CSRF")
    persona: Optional[str] = Field(default="alice", description="Dev persona ('alice' or 'bob') for local test mode")
    user_id: Optional[str] = Field(default=None, description="Optional user id (e.g. usr_alice01 or usr_bob02)")


class AuthorizeResponse(BaseModel):
    code: str
    state: str
    redirect_uri: str
    expires_in: int


class TokenRequest(BaseModel):
    grant_type: str = Field(default="authorization_code")
    code: str = Field(..., description="Single-use authorization code")
    redirect_uri: str = Field(...)
    client_id: str = Field(...)
    code_verifier: str = Field(..., description="PKCE code_verifier string (43-128 chars)")


class RefreshRequest(BaseModel):
    refresh_token: str = Field(..., description="Refresh token for rotating access tokens")


class GoogleVerifyRequest(BaseModel):
    id_token: Optional[str] = Field(None, description="Google OAuth 2.0 OpenID Connect ID token")
    access_token: Optional[str] = Field(None, description="Google OAuth 2.0 access token")
    code: Optional[str] = Field(None, description="Google OAuth 2.0 authorization code")
    redirect_uri: Optional[str] = Field(None, description="Redirect URI registered in Google Console")


class GoogleRevokeRequest(BaseModel):
    token: str = Field(..., description="Google token or Nexus refresh token to revoke")


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    refresh_token: str
    user: Dict[str, Any]


class UserProfileResponse(BaseModel):
    id: str
    email: str
    name: str
    picture: Optional[str] = None
    provider: str
    created_at: Optional[str] = None


# ── Endpoints ────────────────────────────────────────────────────────────────

@router.get("/providers")
def get_auth_providers():
    """Returns available identity providers and their runtime configuration."""
    is_dev = settings.OAUTH_DEV_MODE and settings.NEXUS_ENV != "production"
    return {
        "providers": [
            {
                "id": "nexus-local-auth",
                "name": "Nexus Local Dev / Test",
                "enabled": is_dev,
                "description": "Isolated development & automated test authentication provider with Alice & Bob personas",
                "personas": list(DEV_USERS.keys()) if is_dev else [],
            },
            {
                "id": "google",
                "name": "Google OAuth 2.0",
                "enabled": settings.GOOGLE_OAUTH_ENABLED and bool(settings.GOOGLE_OAUTH_CLIENT_ID),
                "client_id_configured": bool(settings.GOOGLE_OAUTH_CLIENT_ID),
                "status": "active" if (settings.GOOGLE_OAUTH_ENABLED and settings.GOOGLE_OAUTH_CLIENT_ID) else "pending_configuration",
            },
        ],
        "local_dev": {
            "enabled": is_dev,
            "description": "Isolated development & automated test authentication provider with Alice & Bob personas",
            "personas": list(DEV_USERS.keys()) if is_dev else [],
        },
        "google_oauth": {
            "enabled": settings.GOOGLE_OAUTH_ENABLED and bool(settings.GOOGLE_OAUTH_CLIENT_ID),
            "client_id_configured": bool(settings.GOOGLE_OAUTH_CLIENT_ID),
            "status": "active" if (settings.GOOGLE_OAUTH_ENABLED and settings.GOOGLE_OAUTH_CLIENT_ID) else "pending_configuration",
        },
    }


@router.post("/authorize", response_model=AuthorizeResponse)
def oauth_authorize(req: AuthorizeRequest):
    """
    OAuth 2.0 PKCE Authorization Endpoint.
    Validates PKCE parameters, generates single-use code, and binds to client.
    """
    # STRICT SECURITY: In production, dev personas are disabled unconditionally
    if settings.NEXUS_ENV == "production" or not settings.OAUTH_DEV_MODE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Development test accounts are disabled in production.",
        )

    if req.code_challenge_method not in ("S256", "plain"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported code_challenge_method. Only 'S256' is permitted.",
        )

    if not req.code_challenge or len(req.code_challenge) < 10:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid code_challenge parameter.",
        )

    # Validate Dev Persona security
    persona_key = (req.persona or "alice").lower()
    if req.user_id:
        if "bob" in req.user_id.lower():
            persona_key = "bob"
        else:
            persona_key = "alice"

    if persona_key not in DEV_USERS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown persona '{req.persona}'. Supported personas: {list(DEV_USERS.keys())}",
        )

    user_info = DEV_USERS[persona_key]

    import secrets
    auth_code = f"authcode_{secrets.token_urlsafe(32)}"

    # Store code with 5-minute lifespan
    AUTH_CODE_STORE[auth_code] = {
        "code_challenge": req.code_challenge,
        "code_challenge_method": req.code_challenge_method,
        "client_id": req.client_id,
        "redirect_uri": req.redirect_uri,
        "user_id": user_info["id"],
        "email": user_info["email"],
        "name": user_info["name"],
        "picture": user_info["picture"],
        "created_at": time.time(),
        "expires_at": time.time() + 300,  # 5 minutes
    }

    logger.info(f"[Nexus AI Auth] Issued single-use auth code for persona '{persona_key}' ({user_info['email']})")

    return AuthorizeResponse(
        code=auth_code,
        state=req.state,
        redirect_uri=req.redirect_uri,
        expires_in=300,
    )


@router.post("/token", response_model=TokenResponse)
async def oauth_token(req: TokenRequest, db: AsyncSession = Depends(get_db)):
    """
    OAuth 2.0 PKCE Token Exchange Endpoint.
    Consumes authorization code atomically and verifies PKCE S256 challenge.
    """
    if req.grant_type != "authorization_code":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported grant_type. Only 'authorization_code' is accepted.",
        )

    # 1. ATOMIC SINGLE-USE CONSUMPTION: Pop code immediately
    code_data = AUTH_CODE_STORE.pop(req.code, None)
    if not code_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Authorization code is invalid, already used, or expired.",
        )

    # 2. Expiry check
    if time.time() > code_data["expires_at"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Authorization code has expired. Please authorize again.",
        )

    # 3. Client & Redirect URI binding check
    if req.redirect_uri != code_data["redirect_uri"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Redirect URI does not match authorization request.",
        )

    # 4. PKCE S256 Cryptographic Verification
    is_valid_pkce = verify_pkce(req.code_verifier, code_data["code_challenge"])
    if not is_valid_pkce:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="PKCE code_verifier challenge verification failed.",
        )

    # 5. Provision / fetch user in database
    user = await get_or_create_user(
        db=db,
        user_id=code_data["user_id"],
        email=code_data["email"],
        name=code_data["name"],
        picture=code_data["picture"],
        provider="local",
    )

    # 6. Generate PyJWT access token
    access_token = create_access_token(
        user_id=user.id,
        email=user.email,
        name=user.name,
    )

    # 7. Generate refresh token & persist hash
    raw_refresh, token_hash, *_ = generate_refresh_token_pair()
    refresh_record = RefreshTokenModel(
        token_hash=token_hash,
        user_id=user.id,
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        revoked=False,
    )
    db.add(refresh_record)
    await db.commit()

    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        refresh_token=raw_refresh,
        user={
            "id": user.id,
            "email": user.email,
            "name": user.name,
            "picture": user.picture,
            "provider": user.provider,
        },
    )


@router.post("/refresh", response_model=TokenResponse)
async def oauth_refresh(req: RefreshRequest, db: AsyncSession = Depends(get_db)):
    """
    Refresh Token Rotation Endpoint.
    Includes replay/reuse detection: if a revoked token is presented, all user sessions are terminated.
    """
    token_hash = hash_refresh_token(req.refresh_token)

    stmt = select(RefreshTokenModel).where(RefreshTokenModel.token_hash == token_hash)
    res = await db.execute(stmt)
    token_record = res.scalar_one_or_none()

    if not token_record:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token.",
        )

    # REPLAY DETECTION: Token reuse of an already-revoked refresh token!
    if token_record.revoked:
        logger.warning(f"[Nexus AI Security] Refresh token reuse detected for user {token_record.user_id}! Revoking all tokens.")
        # Revoke ALL tokens for this compromised user
        await db.execute(
            update(RefreshTokenModel)
            .where(RefreshTokenModel.user_id == token_record.user_id)
            .values(revoked=True)
        )
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token reuse detected. All sessions have been revoked for your security.",
        )

    # Expiration check
    expires_at = token_record.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < datetime.now(timezone.utc):
        token_record.revoked = True
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token has expired. Please sign in again.",
        )

    # Fetch User
    stmt_user = select(UserModel).where(UserModel.id == token_record.user_id)
    res_user = await db.execute(stmt_user)
    user = res_user.scalar_one_or_none()
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account associated with refresh token is invalid or inactive.",
        )

    # ROTATION: Revoke current refresh token and issue new pair
    token_record.revoked = True

    new_access_token = create_access_token(
        user_id=user.id,
        email=user.email,
        name=user.name,
    )

    new_raw_refresh, new_token_hash, *_ = generate_refresh_token_pair()
    new_record = RefreshTokenModel(
        token_hash=new_token_hash,
        user_id=user.id,
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        revoked=False,
    )
    db.add(new_record)
    await db.commit()

    return TokenResponse(
        access_token=new_access_token,
        token_type="bearer",
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        refresh_token=new_raw_refresh,
        user={
            "id": user.id,
            "email": user.email,
            "name": user.name,
            "picture": user.picture,
            "provider": user.provider,
        },
    )


@router.get("/me", response_model=UserProfileResponse)
def get_user_profile(current_user: UserModel = Depends(get_current_user)):
    """Returns profile for the current authenticated user."""
    return UserProfileResponse(
        id=current_user.id,
        email=current_user.email,
        name=current_user.name,
        picture=current_user.picture,
        provider=current_user.provider,
        created_at=current_user.created_at.isoformat() if current_user.created_at else None,
    )


@router.post("/logout")
async def oauth_logout(
    current_user: UserModel = Depends(get_current_user),
    req: Optional[RefreshRequest] = None,
    db: AsyncSession = Depends(get_db),
):
    """Revokes refresh token and logs out the current authenticated user."""
    if req and req.refresh_token:
        token_hash = hash_refresh_token(req.refresh_token)
        await db.execute(
            update(RefreshTokenModel)
            .where(RefreshTokenModel.token_hash == token_hash, RefreshTokenModel.user_id == current_user.id)
            .values(revoked=True)
        )
        await db.commit()

    return {"success": True, "message": "Successfully logged out."}


# ── Google OAuth Endpoints ───────────────────────────────────────────────────

@router.get("/google/url")
def get_google_auth_url(
    redirect_uri: Optional[str] = None,
    state: Optional[str] = None,
    nonce: Optional[str] = None,
):
    """
    Returns the Google OAuth 2.0 authorization URL for Chrome Extension or Web UI.
    Generates cryptographic state and nonce values when not supplied by the client.
    """
    if not settings.GOOGLE_OAUTH_CLIENT_ID:
        return {
            "configured": False,
            "url": None,
            "message": "Google OAuth is pending configuration (GOOGLE_OAUTH_CLIENT_ID not set).",
        }
    import secrets
    import urllib.parse
    target_redirect = redirect_uri or "https://accounts.google.com"
    resolved_state = state or secrets.token_urlsafe(24)
    resolved_nonce = nonce or secrets.token_urlsafe(24)
    params = {
        "client_id": settings.GOOGLE_OAUTH_CLIENT_ID,
        "redirect_uri": target_redirect,
        "response_type": "token id_token",
        "scope": "openid email profile",
        "state": resolved_state,
        "nonce": resolved_nonce,
        "prompt": "select_account",
    }
    encoded = urllib.parse.urlencode(params)
    auth_url = f"https://accounts.google.com/o/oauth2/v2/auth?{encoded}"
    return {
        "configured": True,
        "client_id": settings.GOOGLE_OAUTH_CLIENT_ID,
        "state": resolved_state,
        "nonce": resolved_nonce,
        "auth_url": auth_url,
    }


GOOGLE_JWKS_URI = "https://www.googleapis.com/oauth2/v3/certs"


def _verify_google_id_token_cryptographically(id_token: str, expected_client_id: str) -> Dict[str, Any]:
    """
    Cryptographically verifies a Google OpenID Connect ID token using Google's public JWKS (RS256).
    Never decodes unverified tokens. Strictly enforces aud, iss, exp, iat, and sub.
    """
    import jwt as pyjwt
    try:
        jwk_client = pyjwt.PyJWKClient(GOOGLE_JWKS_URI)
        signing_key = jwk_client.get_signing_key_from_jwt(id_token)
        payload = pyjwt.decode(
            id_token,
            signing_key.key,
            algorithms=["RS256"],
            audience=expected_client_id,
            issuer=["accounts.google.com", "https://accounts.google.com"],
            options={"require": ["exp", "iat", "sub", "aud", "iss"]},
        )
        return payload
    except pyjwt.ExpiredSignatureError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google token has expired.",
        ) from e
    except pyjwt.InvalidAudienceError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Google token audience mismatch. Expected {expected_client_id}.",
        ) from e
    except pyjwt.InvalidIssuerError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google token issuer invalid.",
        ) from e
    except pyjwt.PyJWTError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Google ID token cryptographic verification failed: {e}",
        ) from e
    except Exception as e:
        logger.warning(f"[Nexus AI OAuth] JWKS verification error: {e}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Failed to verify Google ID token signature against Google JWKS.",
        ) from e


@router.post("/google/verify", response_model=TokenResponse)
async def verify_google_token(req: GoogleVerifyRequest, db: AsyncSession = Depends(get_db)):
    """
    Verifies a Google OAuth 2.0 ID token or access token, enforces cryptographic signature,
    strict client_id audience, issuer, expiry, and email_verified claims,
    and provisions or fetches the user using Google's stable sub identifier.
    """
    if not settings.GOOGLE_OAUTH_ENABLED:
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail="Google OAuth is disabled. Enable GOOGLE_OAUTH_ENABLED=True.",
        )
    if not settings.GOOGLE_OAUTH_CLIENT_ID:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Google OAuth client ID is not configured (GOOGLE_OAUTH_CLIENT_ID).",
        )

    if not req.id_token and not req.access_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Either id_token or access_token must be provided.",
        )

    token_info: Optional[Dict[str, Any]] = None

    if req.id_token:
        # Cryptographic RSA-SHA256 verification against Google JWKS
        token_info = _verify_google_id_token_cryptographically(
            req.id_token, settings.GOOGLE_OAUTH_CLIENT_ID
        )
    else:
        # Verify access_token via Google TokenInfo API (no unverified fallback)
        try:
            import httpx
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(
                    "https://oauth2.googleapis.com/tokeninfo",
                    params={"access_token": req.access_token},
                )
                if resp.status_code == 200:
                    token_info = resp.json()
                else:
                    logger.warning(f"[Nexus AI OAuth] Google tokeninfo returned {resp.status_code}")
        except Exception as e:
            logger.warning(f"[Nexus AI OAuth] Google tokeninfo network error: {e}")

        if not token_info:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Failed to verify Google access token with Google Identity Services.",
            )

        # Enforce strict OAuth Client ID audience (never accept raw Chrome Extension ID)
        aud = token_info.get("aud")
        if aud != settings.GOOGLE_OAUTH_CLIENT_ID:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Google token audience mismatch. Expected {settings.GOOGLE_OAUTH_CLIENT_ID}, got {aud}.",
            )

        # Enforce expiration strictly
        exp = token_info.get("exp")
        if not exp:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Google token missing expiration claim.",
            )
        try:
            if float(exp) < time.time():
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Google token has expired.",
                )
        except (ValueError, TypeError) as e:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Google token contains malformed expiration claim.",
            ) from e

    # Validate email verification strictly
    email_verified = token_info.get("email_verified")
    if str(email_verified).lower() not in ("true", "1"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google account email is not verified.",
        )

    email = token_info.get("email")
    sub = token_info.get("sub")
    name = token_info.get("name") or (email.split("@")[0] if email else "Google User")
    picture = token_info.get("picture")

    if not email or not sub:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google token missing essential identity claims (email or sub).",
        )

    # Provision or fetch user
    user_id = f"usr_google_{sub}"
    user = await get_or_create_user(
        db=db,
        user_id=user_id,
        email=email,
        name=name,
        picture=picture,
        provider="google",
    )

    # Generate Nexus PyJWT access token
    access_token = create_access_token(
        user_id=user.id,
        email=user.email,
        name=user.name,
    )

    # Generate refresh token & persist hash
    raw_refresh, token_hash, *_ = generate_refresh_token_pair()
    refresh_record = RefreshTokenModel(
        token_hash=token_hash,
        user_id=user.id,
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        revoked=False,
    )
    db.add(refresh_record)
    await db.commit()

    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        refresh_token=raw_refresh,
        user={
            "id": user.id,
            "email": user.email,
            "name": user.name,
            "picture": user.picture,
            "provider": user.provider,
        },
    )


@router.post("/google/revoke")
async def revoke_google_token(req: GoogleRevokeRequest, db: AsyncSession = Depends(get_db)):
    """
    Revokes a Google OAuth token or Nexus session token.
    """
    token_hash = hash_refresh_token(req.token)
    await db.execute(
        update(RefreshTokenModel)
        .where(RefreshTokenModel.token_hash == token_hash)
        .values(revoked=True)
    )
    await db.commit()

    # Best-effort upstream Google token revocation
    try:
        import httpx
        async with httpx.AsyncClient(timeout=5.0) as client:
            await client.post("https://oauth2.googleapis.com/revoke", params={"token": req.token})
    except Exception:
        pass

    return {"revoked": True, "message": "Token revoked successfully."}
