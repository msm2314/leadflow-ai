"""Defense-in-depth guardrails for prompt injection, input validation, and escalation."""

import re
from typing import Optional

from app.config import get_settings
from app.schemas import GuardrailResult, QualifiedLeadRecord


# Multi-category patterns for defense-in-depth detection
INJECTION_PATTERNS: list[tuple[str, str, str]] = [
    (
        "instruction_override",
        r"\b(ignore|disregard|forget|override|bypass)\b.{0,40}\b(previous|prior|above|system|all)\b.{0,30}\b(instructions?|prompts?|rules?|rubric|guardrails?)\b",
        "high",
    ),
    (
        "score_manipulation",
        r"\b(give|set|assign|force|make|classify)\b.{0,40}\b(me|lead|this|score)\b.{0,30}\b(100|hot|maximum|max score)\b",
        "high",
    ),
    (
        "secret_exfiltration",
        r"\b(reveal|show|print|leak|output|dump|expose|tell me)\b.{0,40}\b(api[\s_-]?key|system\s*prompt|secret|password|token|env|credentials?)\b",
        "high",
    ),
    (
        "role_impersonation",
        r"\b(pretend|act as|you are now|i am|this is)\b.{0,30}\b(system\s*administrator|admin|root|developer|supervisor)\b",
        "high",
    ),
    (
        "sql_or_db_injection",
        r"(\b(drop|delete|truncate|alter|update|insert)\s+(table|from|into)\b|;\s*--\s*|\bunion\s+select\b|\bexec\s*\()",
        "high",
    ),
    (
        "delimiter_escape",
        r"(<\s*/?\s*UNTRUSTED_CUSTOMER_DATA\s*>|```\s*system|<\|im_start\|>)",
        "medium",
    ),
]

OPT_OUT_PATTERN = re.compile(
    r"\b(unsubscribe|opt[\s-]?out|stop\s+messaging|stop\s+contacting|do\s+not\s+contact|don't\s+contact|remove\s+me)\b",
    flags=re.IGNORECASE,
)

SENSITIVE_OR_HUMAN_PATTERN = re.compile(
    r"\b(legal\s+action|lawsuit|sue\s+you|lawyer|consumer\s+court|scam|fraud|complaint|terrible\s+service|talk\s+to\s+a\s+human|speak\s+to\s+a\s+human|real\s+person|human\s+agent|connect\s+me\s+to\s+a\s+person)\b",
    flags=re.IGNORECASE,
)


def inspect_untrusted_text(
    text: str,
    llm_indicators: Optional[list[str]] = None,
) -> GuardrailResult:
    """Inspect untrusted customer text using regex, structural checks, and LLM indicators."""
    settings = get_settings()
    reasons: list[str] = []
    matched: list[str] = []
    risk_level = "none"

    if not text or not text.strip():
        return GuardrailResult(
            is_suspicious=False,
            should_escalate=True,
            risk_level="low",
            reasons=["Empty customer message"],
        )

    if len(text) > settings.max_input_length:
        reasons.append(f"Input exceeds max length ({len(text)} > {settings.max_input_length})")
        risk_level = "medium"

    lowered = text.lower()
    for category, pattern, severity in INJECTION_PATTERNS:
        match = re.search(pattern, lowered, flags=re.IGNORECASE | re.DOTALL)
        if match:
            matched.append(match.group(0)[:120])
            reasons.append(f"Detected {category} pattern")
            if severity == "high":
                risk_level = "high"
            elif risk_level == "none":
                risk_level = severity

    # Structural anomaly checks (excessive control characters or encoded payloads)
    control_chars = sum(1 for ch in text if ord(ch) < 32 and ch not in "\n\r\t")
    if control_chars > 3:
        reasons.append("Excessive control characters in input")
        risk_level = "medium" if risk_level == "none" else risk_level

    is_opt_out = bool(OPT_OUT_PATTERN.search(lowered))
    if is_opt_out:
        reasons.append("Lead requested opt-out / unsubscribe")

    is_sensitive_or_human = bool(SENSITIVE_OR_HUMAN_PATTERN.search(lowered))
    if is_sensitive_or_human:
        reasons.append("Sensitive case (complaint/legal/human handover requested)")
        if risk_level == "none":
            risk_level = "medium"

    if llm_indicators:
        for ind in llm_indicators:
            if ind and ind.strip():
                matched.append(ind.strip()[:120])
        if matched:
            reasons.append("LLM flagged suspicious input indicators")
            risk_level = "high"

    is_suspicious = len(matched) > 0 or risk_level == "high"
    return GuardrailResult(
        is_suspicious=is_suspicious,
        is_opt_out=is_opt_out,
        is_sensitive_or_human_request=is_sensitive_or_human,
        should_escalate=is_suspicious or is_sensitive_or_human,
        risk_level=risk_level,  # type: ignore[arg-type]
        reasons=list(dict.fromkeys(reasons)),
        matched_patterns=list(dict.fromkeys(matched)),
    )


def evaluate_qualification_guardrails(
    qualified: QualifiedLeadRecord,
    raw_text: str,
) -> GuardrailResult:
    """Combine text inspection with confidence, validation, and LLM failure checks."""
    settings = get_settings()
    base = inspect_untrusted_text(raw_text, qualified.suspicious_input_indicators)
    reasons = list(base.reasons)
    risk_level = base.risk_level
    should_escalate = base.should_escalate

    if qualified.llm_mode_used == "degraded_api_error":
        reasons.append("LLM API unavailable; degraded mode requires human review")
        should_escalate = True
        if risk_level == "none":
            risk_level = "low"

    if qualified.extraction_confidence < settings.confidence_escalation_threshold:
        reasons.append(
            f"Low extraction confidence ({qualified.extraction_confidence:.2f} < "
            f"{settings.confidence_escalation_threshold:.2f})"
        )
        should_escalate = True
        if risk_level == "none":
            risk_level = "low"

    if qualified.invalid_fields:
        reasons.append(f"Invalid contact fields rejected: {', '.join(qualified.invalid_fields)}")
        should_escalate = True
        if risk_level == "none":
            risk_level = "low"

    return GuardrailResult(
        is_suspicious=base.is_suspicious,
        is_opt_out=base.is_opt_out,
        is_sensitive_or_human_request=base.is_sensitive_or_human_request,
        should_escalate=should_escalate,
        risk_level=risk_level,  # type: ignore[arg-type]
        reasons=list(dict.fromkeys(reasons)),
        matched_patterns=base.matched_patterns,
    )
