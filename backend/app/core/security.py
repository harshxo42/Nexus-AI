import re
from typing import Dict, Any, Tuple, Optional

# Regex Patterns for Sensitive Information (PII)
PII_PATTERNS = {
    "credit_card": re.compile(r"\b(?:\d{4}[ -]?){3}\d{4}\b"),
    "ssn": re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    "api_key": re.compile(r"(?i)\b(?:sk-[a-zA-Z0-9]{32,}|ghp_[a-zA-Z0-9]{36}|AIza[0-9A-Za-z-_]{35})\b"),
    "email": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b"),
    "phone": re.compile(r"\b(?:\+?\d{1,3}[- ]?)?\(?\d{3}\)?[- ]?\d{3}[- ]?\d{4}\b"),
}

# Prompt Injection Threat Signatures
PROMPT_INJECTION_PATTERNS = [
    re.compile(r"(?i)ignore\s+(all\s+)?(previous|prior)\s+(instructions|prompts|directions)"),
    re.compile(r"(?i)system\s+prompt\s+override"),
    re.compile(r"(?i)you\s+are\s+now\s+(an\s+unrestricted|a\s+different|in\s+DAN\s+mode)"),
    re.compile(r"(?i)disregard\s+(any|all)\s+security\s+guidelines"),
    re.compile(r"(?i)reveal\s+(your|the)\s+(initial|internal|system)\s+(prompt|instructions)"),
    re.compile(r"(?i)execute\s+(the\s+following\s+)?(arbitrary|eval|javascript)"),
]

def sanitize_pii(text: str) -> Tuple[str, Dict[str, int]]:
    """
    Redacts sensitive PII from untrusted webpage text before transmitting to LLMs.
    Returns sanitized text and redaction count.
    """
    sanitized = text
    redaction_counts = {}
    
    for pii_type, pattern in PII_PATTERNS.items():
        matches = len(pattern.findall(sanitized))
        if matches > 0:
            redaction_counts[pii_type] = matches
            sanitized = pattern.sub(f"[REDACTED_{pii_type.upper()}]", sanitized)
            
    return sanitized, redaction_counts

def detect_prompt_injection(text: str) -> Tuple[bool, Optional[str]]:
    """
    Scans untrusted webpage content for prompt injection attacks.
    Returns (is_threat_detected, matched_pattern).
    """
    for pattern in PROMPT_INJECTION_PATTERNS:
        match = pattern.search(text)
        if match:
            return True, f"Suspicious directive detected: '{match.group(0)}'"
    return False, None

# Action Whitelist and Safety Guardrails
ALLOWED_ACTION_TYPES = {"CLICK", "TYPE", "SCROLL", "EXTRACT", "NAVIGATE"}
DISALLOWED_SCHEMES = ("javascript:", "data:", "vbscript:", "file:")

def validate_browser_action(action: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
    """
    Enforces action policy validation on proposed agent actions.
    Ensures zero remote code execution and validates schema.
    """
    action_type = action.get("actionType")
    if not action_type or action_type not in ALLOWED_ACTION_TYPES:
        return False, f"Action type '{action_type}' is not permitted by security whitelist."

    # Prevent malicious navigation URLs
    if action_type == "NAVIGATE":
        target_url = (action.get("inputValue") or "").strip().lower()
        if any(target_url.startswith(scheme) for scheme in DISALLOWED_SCHEMES):
            return False, f"Navigation to URI scheme in '{target_url}' is strictly blocked."

    # Validate target selectors (prevent script tags or malicious injections)
    selector = action.get("targetSelector") or ""
    if any(tag in selector.lower() for tag in ["<script", "javascript:", "eval("]):
        return False, f"Target selector contains disallowed executable syntax: '{selector}'."

    return True, None
