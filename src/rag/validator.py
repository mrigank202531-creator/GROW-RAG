from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse


def _extract_urls(text: str) -> list[str]:
    return re.findall(r"https?://[^\s)]+", text or "")


def _sentence_count(text: str) -> int:
    # Simple sentence split; good enough for short factual responses.
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", (text or "").strip()) if p.strip()]
    return len(parts)


def _normalize_url(url: str) -> str:
    # Trim common trailing punctuation.
    return url.rstrip(".,;]")


def validate_answer(answer: str, allowed_urls: list[str], freshness_date: str) -> dict[str, Any]:
    text = (answer or "").strip()
    urls = [_normalize_url(u) for u in _extract_urls(text)]
    allowed = set(allowed_urls)
    url_ok = len(urls) == 1 and urls[0] in allowed
    freshness_line = f"Last updated from sources: {freshness_date}"
    has_freshness = freshness_line in text
    sentences = _sentence_count(text)
    length_ok = 0 < sentences <= 3

    # Basic safety checks
    lowered = text.lower()
    disallowed_patterns = [
        r"\byou should\b",
        r"\bi recommend\b",
        r"\bbuy\b",
        r"\bsell\b",
        r"\bhold\b",
        r"\bguaranteed\b",
        r"\bwill return\b",
    ]
    safety_ok = not any(re.search(p, lowered) for p in disallowed_patterns)

    ok = url_ok and has_freshness and length_ok and safety_ok
    return {
        "ok": ok,
        "url_ok": url_ok,
        "has_freshness": has_freshness,
        "length_ok": length_ok,
        "safety_ok": safety_ok,
        "sentence_count": sentences,
        "urls": urls,
        "expected_freshness_line": freshness_line,
    }


def build_fallback_answer(*, citation_url: str, freshness_date: str, reason: str = "not_found") -> str:
    if reason == "pii":
        msg = "I can’t help with requests that include personal information. Please ask a factual mutual fund question without sharing PII."
    elif reason == "advice":
        msg = "I can only share factual information from approved Groww pages and cannot provide investment advice or recommendations."
    elif reason == "performance":
        msg = "I can’t compare or predict returns. I can only share factual details from the approved Groww fund pages."
    elif reason == "not_found":
        msg = "I could not find this information in the approved sources."
    else:
        msg = "I can only provide factual information from the approved sources."
    # Keep to <=3 sentences total including freshness line and citation as part of text.
    return f"{msg} Source: {citation_url} Last updated from sources: {freshness_date}"
