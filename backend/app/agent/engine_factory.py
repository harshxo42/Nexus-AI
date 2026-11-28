"""
Centralized Decision Engine Factory & Status Inspector for Nexus AI.
Single source of truth for engine selection across agent API and LangGraph orchestrator.
"""
import os
from typing import Optional, Dict, Any
from backend.app.agent.engine import DecisionEngine
from backend.app.agent.mock_adapter import DeterministicMockDecisionAdapter
from backend.app.agent.gemini_decision_adapter import GeminiDecisionAdapter
from backend.app.agent.jev_adapter import JevDecisionAdapter
from backend.app.core.config import settings


def get_decision_engine(requested_engine: Optional[str] = None) -> DecisionEngine:
    """
    Selects the active DecisionEngine based on explicit request or environment config:
    - requested_engine == "gemini": GeminiDecisionAdapter
    - requested_engine == "jev": JevDecisionAdapter (live if TYPESAFE_API_KEY set; else simulated in dev/demo)
    - requested_engine == "jev-mock": JevDecisionAdapter(api_key="") (explicit demo/simulated mode)
    - requested_engine == "mock": DeterministicMockDecisionAdapter
    - None (default):
        * Under pytest: DeterministicMockDecisionAdapter
        * DECISION_ENGINE == "jev": JevDecisionAdapter
        * AI_PROVIDER == "gemini" and GEMINI_API_KEY: GeminiDecisionAdapter
        * Otherwise: DeterministicMockDecisionAdapter
    """
    is_prod_strict = settings.is_production and not settings.ALLOW_MOCK_IN_PRODUCTION

    if requested_engine is not None:
        req = requested_engine.strip().lower()
        if req == "gemini":
            if is_prod_strict and not (settings.GEMINI_API_KEY and settings.GEMINI_API_KEY.strip()):
                raise PermissionError("Gemini API key is not configured for production.")
            return GeminiDecisionAdapter()
        if req == "jev":
            has_jev_key = bool(settings.TYPESAFE_API_KEY and settings.TYPESAFE_API_KEY.strip())
            if is_prod_strict and not has_jev_key:
                raise PermissionError(
                    "Jev Live is not configured (TYPESAFE_API_KEY missing) and simulated mode is disabled in production."
                )
            return JevDecisionAdapter()
        if req == "jev-mock":
            if is_prod_strict:
                raise PermissionError(
                    "Simulated Jev mode is restricted to development/demo environments and disabled in production."
                )
            return JevDecisionAdapter(api_key="")
        if req == "mock":
            if is_prod_strict:
                raise PermissionError("Mock decision engine is disabled in production.")
            return DeterministicMockDecisionAdapter()
        raise ValueError(
            f"Unknown decision engine '{requested_engine}'. Valid options: gemini, jev, jev-mock, mock."
        )

    if os.getenv("PYTEST_CURRENT_TEST"):
        return DeterministicMockDecisionAdapter()
    if settings.DECISION_ENGINE == "jev":
        has_jev_key = bool(settings.TYPESAFE_API_KEY and settings.TYPESAFE_API_KEY.strip())
        if is_prod_strict and not has_jev_key:
            raise RuntimeError("DECISION_ENGINE=jev in production requires TYPESAFE_API_KEY.")
        return JevDecisionAdapter()
    if settings.AI_PROVIDER == "gemini" and settings.GEMINI_API_KEY:
        return GeminiDecisionAdapter()
    return DeterministicMockDecisionAdapter()


def build_engine_status(engine: DecisionEngine, connectivity_verified: bool = False) -> Dict[str, Any]:
    """
    Builds a safe, key-free status summary for the active decision engine.
    Distinguishes configured credentials ('configured', connectivity_verified=False)
    from verified live API connectivity ('live', connectivity_verified=True).
    """
    provider = getattr(engine, "provider_name", "mock")
    is_simulated = bool(getattr(engine, "is_simulated", True))
    is_live = bool(getattr(engine, "is_live", False))
    has_gemini_key = bool(settings.GEMINI_API_KEY and settings.GEMINI_API_KEY.strip())
    has_jev_key = bool(settings.TYPESAFE_API_KEY and settings.TYPESAFE_API_KEY.strip())
    mock_allowed = not settings.is_production or settings.ALLOW_MOCK_IN_PRODUCTION

    if provider == "gemini" and not is_live:
        label = "Gemini — Not Configured (Mock Fallback)"
        status = "not_configured"
    elif provider == "gemini":
        label = "Gemini — Live (Verified)" if connectivity_verified else "Gemini — Configured (Unverified)"
        status = "live" if connectivity_verified else "configured"
    elif provider == "jev":
        label = "Jev System One — Live (Verified)" if connectivity_verified else "Jev System One — Configured (Unverified)"
        status = "live" if connectivity_verified else "configured"
    elif provider == "jev-mock":
        label = "Jev System One — Demo (Simulated)"
        status = "simulated"
    else:
        label = "Deterministic Mock — Development"
        status = "simulated"

    return {
        "engine": provider,
        "is_simulated": is_simulated,
        "is_live": is_live,
        "connectivity_verified": connectivity_verified if is_live else False,
        "status": status,
        "gemini_configured": has_gemini_key,
        "jev_configured": has_jev_key,
        "mock_allowed": mock_allowed,
        "label": label,
        "available_engines": [
            {
                "id": "gemini",
                "name": "Gemini",
                "status": ("live" if connectivity_verified else "configured") if has_gemini_key else "not_configured",
                "badge": ("Live (Verified)" if connectivity_verified else "Configured (Unverified)") if has_gemini_key else "Not Configured",
                "selectable": has_gemini_key or mock_allowed,
            },
            {
                "id": "jev-mock",
                "name": "Jev Mock",
                "status": "simulated" if mock_allowed else "disabled",
                "badge": "Demo / Simulated" if mock_allowed else "Disabled in Prod",
                "selectable": mock_allowed,
            },
            {
                "id": "jev",
                "name": "Jev Live",
                "status": ("live" if connectivity_verified else "configured") if has_jev_key else "not_configured",
                "badge": ("Live (Verified)" if connectivity_verified else "Configured (Unverified)") if has_jev_key else "Not Configured",
                "selectable": has_jev_key,
            },
        ],
    }
