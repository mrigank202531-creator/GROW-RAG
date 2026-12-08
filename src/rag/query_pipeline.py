from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from src.config import load_config
from src.rag.guardrails import classify_query
from src.rag.llm_client import LLMNotConfiguredError, generate_answer
from src.rag.prompt_builder import build_grounded_prompt
from src.rag.retriever import retrieve_chunks
from src.rag.validator import build_fallback_answer, validate_answer
from src.utils import ensure_dir, now_iso


def _project_root(config_path: str | Path) -> Path:
    cfg_path = Path(config_path)
    if cfg_path.parent.name == "config":
        return cfg_path.resolve().parent.parent
    return Path.cwd()


def _format_freshness_date(chunks: list[dict[str, Any]], config: dict[str, Any]) -> str:
    fmt = config.get("app", {}).get("freshness_date_format", "%Y-%m-%d")
    # Use latest fetched_at among retrieved chunks; fallback to today.
    for chunk in chunks:
        fetched_at = chunk.get("fetched_at")
        if fetched_at:
            try:
                dt = datetime.fromisoformat(str(fetched_at))
                return dt.strftime(fmt)
            except Exception:
                continue
    return datetime.now().astimezone().strftime(fmt)


def _pick_citation_url(chunks: list[dict[str, Any]], allowed_urls: list[str], config: dict[str, Any]) -> str:
    allowed = set(allowed_urls)
    for chunk in chunks:
        url = chunk.get("source_url")
        if url in allowed:
            return url
    # Fallback to AMC page (first allowlisted URL) if retrieval is empty.
    return allowed_urls[0] if allowed_urls else config.get("app", {}).get("educational_link", "")


def _best_fact_chunk(query: str, chunks: list[dict[str, Any]]) -> dict[str, Any] | None:
    q = query.lower()
    patterns = {
        "expense ratio": [r"expense ratio\s*(?:is|:)?\s*[0-9]+(?:\.[0-9]+)?%?"],
        "exit load": [r"exit load[^.]{0,120}"],
        "minimum sip": [r"minimum sip[^.]{0,120}", r"minimum investment[^.]{0,120}"],
        "lock-in": [r"lock-?in[^.]{0,120}", r"3\s*year\s*lock-?in"],
        "benchmark": [r"benchmark[^.]{0,120}"],
        "riskometer": [r"riskometer[^.]{0,120}", r"very high risk[^.]{0,80}"],
    }
    wanted: list[str] = []
    for key, pats in patterns.items():
        if key in q or (key == "lock-in" and "elss" in q):
            wanted.extend(pats)
    if not wanted:
        # Generic fallback: pick first chunk containing a likely fact pattern.
        wanted = [r"expense ratio[^.]{0,80}", r"exit load[^.]{0,80}", r"minimum sip[^.]{0,80}", r"benchmark[^.]{0,80}"]

    for chunk in chunks:
        text = " ".join((chunk.get("text") or "").split())
        for pat in wanted:
            if re.search(pat, text, flags=re.IGNORECASE):
                return chunk
    return chunks[0] if chunks else None


def _local_extract_answer(query: str, chunks: list[dict[str, Any]], citation_url: str, freshness_date: str) -> str:
    # Use retrieved chunks first; if no clear fact found, scan all chunk records from approved corpus.
    candidates = list(chunks)
    try:
        all_chunks_path = Path('data/processed/chunks.jsonl')
        if all_chunks_path.exists():
            for line in all_chunks_path.read_text(encoding='utf-8').splitlines():
                if line.strip():
                    candidates.append(json.loads(line))
    except Exception:
        pass

    q = query.lower()
    # Prefer chunks from a page whose title/url matches scheme tokens in query.
    scheme_tokens = [t for t in re.findall(r"[a-z0-9]+", q) if t not in {"what","is","the","of","for","a","an","how","to","in","on","this","that","fund","direct","plan","growth","hdfc","mutual","period"} and len(t) > 2]
    def page_match(c):
        hay = ((c.get('page_title') or '') + ' ' + (c.get('source_url') or '')).lower()
        return sum(1 for t in scheme_tokens if t in hay)
    candidates.sort(key=lambda c: (page_match(c), c.get('source_url') == citation_url), reverse=True)

    patterns_by_intent = [
        ("minimum sip", [r"(?:min\.?\s*for\s*sip\s*(?:is|:)?\s*(?:₹|rs\.?\s*)[0-9,]+)", r"(?:minimum\s+sip(?:\s+investment)?\s*(?:is|:)?\s*(?:set\s+to\s*)?(?:₹|rs\.?\s*)[0-9,]+)", r"(?:minimum\s+sip[^.\n]{0,80}(?:₹|rs\.?\s*)[0-9,]+)", r"(?:sip\s*minimum[^.\n]{0,40}(?:₹|rs\.?\s*)[0-9,]+)"]),
        ("expense ratio", [r"(?:expense\s+ratio\s*(?:is|:)?\s*[0-9]+(?:\.[0-9]+)?\s*%)", r"(?:expense\s+ratio[^.\n]{0,40}[0-9]+(?:\.[0-9]+)?\s*%)"]),
        ("exit load", [r"(?:exit\s+load[^.\n]{0,180}(?:%|nil|zero)[^.\n]{0,60})", r"(?:exit\s+load\s*(?:is|:)?\s*[^.\n]{0,140})"]),
        ("lock-in", [r"(?:lock-?in(?:\s*period)?\s*(?:of|is|:)?\s*3\s*-?\s*years?[^.\n]{0,40})", r"(?:3\s*-?\s*years?\s*lock-?in[^.\n]{0,40})", r"(?:elss[^.\n]{0,120}3y\s*lock-?in[^.\n]{0,20})", r"(?:3y\s*lock-?in[^.\n]{0,20})"]),
        ("benchmark", [r"(?:fund\s+benchmark\s*(?:is|:)?\s*[^.\n]{0,120})", r"(?:benchmark\s*(?:is|:)?\s*[^.\n]{0,120})"]),
        ("riskometer", [r"(?:riskometer\s*(?:is|:)?\s*[^.\n]{0,120})", r"([^\.\n]*(?:very high risk|moderately high risk|high risk|moderate risk|low to moderate risk|low risk)[^\.\n]{0,60})"]),
    ]
    ordered = sorted(patterns_by_intent, key=lambda x: 0 if x[0] in q or (x[0]=='lock-in' and 'elss' in q) else 1)

    fact = None
    fact_url = citation_url
    for _, pats in ordered:
        for c in candidates:
            text = " ".join((c.get("text") or "").split())
            for pat in pats:
                m = re.search(pat, text, flags=re.IGNORECASE)
                if m:
                    fact = m.group(0).strip(" -:")
                    fact_url = c.get('source_url') or citation_url
                    # avoid useless generic benchmark lines
                    if len(fact) < 8:
                        fact = None
                        continue
                    break
            if fact:
                break
        if fact:
            break

    if not fact:
        # As a last resort, report not found on best matching page.
        return build_fallback_answer(citation_url=citation_url, freshness_date=freshness_date, reason="not_found")

    fact = re.sub(r"\s+", " ", fact).strip().replace(" ,", ",")
    if not fact.endswith('.'):
        fact += '.'
    # Make it a clean factual sentence.
    if not re.match(r'^(the|minimum|expense|exit|lock|fund|benchmark|riskometer)', fact, flags=re.IGNORECASE):
        fact = fact[0].upper() + fact[1:]
    answer = f"{fact} Source: {fact_url} Last updated from sources: {freshness_date}"
    sentences = re.split(r'(?<=[.!?])\s+', answer.strip())
    if len(sentences) > 3:
        answer = ' '.join(sentences[:2] + [sentences[-1]])
    return answer


def _educational_link(config: dict[str, Any], allowed_urls: list[str]) -> str:
    link = config.get("app", {}).get("educational_link")
    if isinstance(link, str) and link.startswith("http"):
        return link
    return allowed_urls[0] if allowed_urls else "https://www.amfiindia.com/investor-corner/knowledge-center"


def _mask_pii_for_log(text: str) -> str:
    masked = re.sub(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b", "[EMAIL]", text)
    masked = re.sub(r"\b(?:\+91[-\s]?)?[6-9]\d{9}\b", "[PHONE]", masked)
    masked = re.sub(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b", "[PAN]", masked, flags=re.IGNORECASE)
    masked = re.sub(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b", "[AADHAAR]", masked)
    return masked


def _save_retrieval_log(project_root: Path, payload: dict[str, Any]) -> None:
    logs_dir = project_root / "logs" / "retrieval"
    ensure_dir(logs_dir)
    ts = datetime.now().astimezone().strftime("%Y%m%dT%H%M%S")
    path = logs_dir / f"query_{ts}.json"
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def answer_query(query: str, config_path: str | Path = "config/app.json") -> dict[str, Any]:
    config = load_config(config_path)
    project_root = _project_root(config_path)
    allowed_urls = config.get("sources", {}).get("allowed_urls", [])

    guard = classify_query(query)
    chunks: list[dict[str, Any]] = []
    freshness_date = _format_freshness_date([], config)

    if not guard.allowed:
        citation = _educational_link(config, allowed_urls) if guard.category in {"advice", "performance"} else _pick_citation_url([], allowed_urls, config)
        if guard.category == "pii":
            citation = _pick_citation_url([], allowed_urls, config)
        freshness_date = _format_freshness_date([], config)
        answer = build_fallback_answer(citation_url=citation, freshness_date=freshness_date, reason=guard.category)
        validation = validate_answer(answer, allowed_urls + ([citation] if citation not in allowed_urls else []), freshness_date)
        result = {
            "query": _mask_pii_for_log(query),
            "answer": answer,
            "citation_url": citation,
            "guardrail": {"allowed": guard.allowed, "category": guard.category, "reason": guard.reason},
            "retrieved_chunks": [],
            "validation": validation,
        }
        _save_retrieval_log(project_root, {"timestamp": now_iso(), **result})
        return result

    chunks = retrieve_chunks(query, config_path=config_path)
    freshness_date = _format_freshness_date(chunks, config)
    citation_url = _pick_citation_url(chunks, allowed_urls, config)

    # Heuristic: if retrieval is weak/empty, return not-found without calling LLM.
    if not chunks:
        answer = build_fallback_answer(citation_url=citation_url, freshness_date=freshness_date, reason="not_found")
    else:
        prompt = build_grounded_prompt(query, chunks, freshness_date)
        try:
            raw = generate_answer(prompt, config_path=config_path)
            answer = raw.strip()
            # Ensure the answer includes the selected citation URL if model omitted/mismatched.
            if citation_url not in answer:
                answer = re.sub(r"https?://[^\s)]+", citation_url, answer, count=1)
                if citation_url not in answer:
                    answer = f"{answer.rstrip()} Source: {citation_url} Last updated from sources: {freshness_date}"
        except LLMNotConfiguredError:
            # Local fallback (no API key/model): extractive, concise, policy-compliant response.
            answer = _local_extract_answer(query, chunks, citation_url, freshness_date)
            # If fallback chose a different approved source URL, align citation_url.
            m = re.search(r"https?://[^\s)]+", answer)
            if m:
                citation_url = m.group(0).rstrip('.,;]')
        except Exception:
            # Smooth fallback for quota/rate-limit/model errors: return extractive answer instead of "not found".
            answer = _local_extract_answer(query, chunks, citation_url, freshness_date)
            m = re.search(r"https?://[^\s)]+", answer)
            if m:
                citation_url = m.group(0).rstrip('.,;]')

        if f"Last updated from sources: {freshness_date}" not in answer:
            # Append/replace freshness line.
            if "Last updated from sources:" in answer:
                answer = re.sub(r"Last updated from sources:.*", f"Last updated from sources: {freshness_date}", answer).strip()
            else:
                answer = f"{answer.rstrip()} Last updated from sources: {freshness_date}"

    validation = validate_answer(answer, allowed_urls, freshness_date)
    if not validation["ok"]:
        # Final safe fallback
        answer = build_fallback_answer(citation_url=citation_url, freshness_date=freshness_date, reason="not_found")
        validation = validate_answer(answer, allowed_urls, freshness_date)

    result = {
        "query": _mask_pii_for_log(query),
        "answer": answer,
        "citation_url": citation_url,
        "guardrail": {"allowed": guard.allowed, "category": guard.category, "reason": guard.reason},
        "retrieved_chunks": [
            {
                "chunk_id": c.get("chunk_id"),
                "source_url": c.get("source_url"),
                "page_title": c.get("page_title"),
                "section": c.get("section"),
                "distance": c.get("distance"),
            }
            for c in chunks
        ],
        "validation": validation,
    }
    _save_retrieval_log(project_root, {"timestamp": now_iso(), **result})
    return result


if __name__ == "__main__":
    import sys
    q = " ".join(sys.argv[1:]).strip() or "What is the expense ratio of HDFC Large Cap Fund Direct Growth?"
    print(json.dumps(answer_query(q), indent=2, ensure_ascii=False))
