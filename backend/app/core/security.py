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
    re.compile(r"(?i)disregard\s+((any|all)\s+)?security\s+guidelines"),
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
ALLOWED_ACTION_TYPES = {
    "CLICK",
    "TYPE",
    "SCROLL",
    "SELECT",
    "NAVIGATE",
    "WAIT_FOR_ELEMENT",
    "EXTRACT",
    "COMPLETE",
    "FAIL",
}
DISALLOWED_SCHEMES = ("javascript:", "data:", "vbscript:", "file:", "blob:")

CONSEQUENTIAL_KEYWORDS = (
    "submit",
    "apply",
    "delete",
    "pay",
    "buy",
    "purchase",
    "order",
    "confirm",
    "transfer",
    "remove",
    "checkout",
    "subscribe",
    "terminate",
)

def is_consequential_action(action: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
    """
    Evaluates whether an action has irreversible or high-consequence impact
    (e.g., submitting forms, purchasing, deleting, or transferring data).
    Human-In-The-Loop approval MUST be enforced regardless of LLM proposed flag.
    """
    action_type = action.get("actionType", "")
    impact = (action.get("impactLevel") or "").lower()
    reasoning = (action.get("reasoning") or "").lower()
    selector = (action.get("targetSelector") or "").lower()
    nexus_id = (action.get("targetNexusId") or "").lower()
    input_val = (action.get("inputValue") or "").lower()

    if impact in ("high", "critical"):
        return True, f"Action impact level '{impact}' requires explicit human approval."

    combined_text = f"{selector} {nexus_id} {reasoning} {input_val}"
    for kw in CONSEQUENTIAL_KEYWORDS:
        if kw in combined_text:
            return True, f"Action involves consequential operation ('{kw}') requiring explicit human approval."

    if action_type == "NAVIGATE":
        # External navigation or domain change requires approval
        return True, "Navigation to new page context requires user authorization."

    return False, None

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
        if not target_url:
            return False, "NAVIGATE action requires non-empty target URL."
        if any(target_url.startswith(scheme) for scheme in DISALLOWED_SCHEMES):
            return False, f"Navigation to URI scheme in '{target_url}' is strictly blocked."

    # Validate target selectors (prevent script tags or malicious injections)
    selector = action.get("targetSelector") or ""
    if any(tag in selector.lower() for tag in ["<script", "javascript:", "eval(", "<iframe"]):
        return False, f"Target selector contains disallowed executable syntax: '{selector}'."

    # Validate SELECT action
    if action_type == "SELECT":
        if not action.get("targetNexusId") and not action.get("targetSelector"):
            return False, "SELECT action requires targetSelector or targetNexusId."

    # Validate WAIT_FOR_ELEMENT
    if action_type == "WAIT_FOR_ELEMENT":
        if not action.get("targetSelector") and not action.get("targetNexusId") and not action.get("inputValue"):
            return False, "WAIT_FOR_ELEMENT requires targetSelector, targetNexusId, or inputValue text."

    return True, None
