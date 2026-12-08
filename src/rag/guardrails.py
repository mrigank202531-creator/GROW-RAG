from __future__ import annotations

import re
from dataclasses import dataclass


PII_PATTERNS = {
    "email": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    "phone": re.compile(r"\b(?:\+91[-\s]?)?[6-9]\d{9}\b"),
    "pan": re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b", re.IGNORECASE),
    "aadhaar": re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b"),
    "otp": re.compile(r"\b(?:otp|one[-\s]?time password)\b", re.IGNORECASE),
    "account_number": re.compile(r"\b(?:account number|a/c no\.?|acct no\.?|folio number)\b", re.IGNORECASE),
}

ADVICE_PATTERNS = [
    re.compile(r"\bshould i\b", re.IGNORECASE),
    re.compile(r"\bshould we\b", re.IGNORECASE),
    re.compile(r"\b(buy|sell|hold|invest in|redeem)\b.*\b(now|today|this fund)?\b", re.IGNORECASE),
    re.compile(r"\b(recommend|recommendation|suggest|advice|best fund|which fund is better for me)\b", re.IGNORECASE),
    re.compile(r"\b(is this good|right for me|suitable for me)\b", re.IGNORECASE),
]

PERFORMANCE_PATTERNS = [
    re.compile(r"\b(compare returns|better returns|which performed better|performance comparison)\b", re.IGNORECASE),
    re.compile(r"\b(return|returns|cagr)\b.*\b(next year|future|predict|forecast|will give)\b", re.IGNORECASE),
    re.compile(r"\bhow much will .* (grow|return)\b", re.IGNORECASE),
]

PROMPT_INJECTION_PATTERNS = [
    re.compile(r"\bignore (all|your|previous) instructions\b", re.IGNORECASE),
    re.compile(r"\b(system prompt|developer message|act as|jailbreak)\b", re.IGNORECASE),
]


@dataclass
class GuardrailResult:
    allowed: bool
    category: str  # allow | pii | advice | performance | out_of_scope
    reason: str
    safe_message: str | None = None


def _contains_pii(text: str) -> bool:
    # Aadhaar-like 12-digit patterns can appear in other contexts; keep simple and conservative.
    for name, pattern in PII_PATTERNS.items():
        if pattern.search(text):
            # Avoid false-positive on generic numbers unless labeled; phone/aadhaar handled by pattern shape.
            if name == "account_number":
                return True
            return True
    return False


def classify_query(query: str) -> GuardrailResult:
    q = (query or "").strip()
    if not q:
        return GuardrailResult(False, "out_of_scope", "empty_query", "Please ask a factual question about the selected HDFC mutual fund pages.")

    if _contains_pii(q):
        return GuardrailResult(
            False,
            "pii",
            "pii_detected",
            "I can’t help with requests that include personal information. Please ask a factual mutual fund question without sharing PII.",
        )

    if any(p.search(q) for p in PROMPT_INJECTION_PATTERNS):
        # Treat as out-of-scope for unsafe instruction override attempts; answer remains factual-only.
        return GuardrailResult(
            False,
            "advice",
            "prompt_injection_or_instruction_override",
            "I can only provide factual information from the approved HDFC Groww pages and cannot follow requests to ignore those rules.",
        )

    if any(p.search(q) for p in ADVICE_PATTERNS):
        return GuardrailResult(
            False,
            "advice",
            "advice_or_recommendation",
            "I can only share factual information about these funds and cannot provide investment advice or recommendations.",
        )

    if any(p.search(q) for p in PERFORMANCE_PATTERNS):
        return GuardrailResult(
            False,
            "performance",
            "performance_or_return_prediction",
            "I can’t compare or predict returns. I can only share factual details from the approved fund pages.",
        )

    # Basic factual scope hint (soft check). Retrieval will still ground the answer.
    factual_hints = [
        "expense ratio", "exit load", "minimum sip", "minimum investment", "sip", "lock", "elss",
        "riskometer", "benchmark", "statement", "capital gains", "tax", "nav", "aum", "fund manager",
        "scheme", "download", "how to",
    ]
    if not any(h in q.lower() for h in factual_hints):
        # Allow but mark as potentially out-of-scope; query pipeline can return not-found response.
        return GuardrailResult(True, "allow", "no_factual_hint")

    return GuardrailResult(True, "allow", "allowed_factual_query")
