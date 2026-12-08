from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from src.config import load_config
from src.index.chroma_store import get_chroma_collection
from src.processing.embedder import EmbeddingModel


def _query_terms(query: str) -> set[str]:
    stop = {
        "what", "is", "the", "of", "for", "a", "an", "how", "to", "in", "on", "this", "that", "fund",
        "direct", "plan", "growth", "hdfc", "mutual",
    }
    terms = {t for t in re.findall(r"[a-z0-9]+", query.lower()) if len(t) > 2 and t not in stop}
    return terms


def _score_chunk(query: str, chunk: dict[str, Any]) -> float:
    terms = _query_terms(query)
    text = (chunk.get("text") or "").lower()
    title = (chunk.get("page_title") or "").lower()
    section = (chunk.get("section") or "").lower()
    url = (chunk.get("source_url") or "").lower()

    overlap = sum(1 for t in terms if t in text)
    title_overlap = sum(2 for t in terms if t in title or t in url)
    section_overlap = sum(1 for t in terms if t in section)
    base = float(chunk.get("score") or 0.0)

    # Small boosts for fact-style queries.
    q = query.lower()
    boosts = 0.0
    fact_map = {
        "expense ratio": ["expense ratio"],
        "exit load": ["exit load"],
        "minimum sip": ["minimum sip", "minimum investment"],
        "lock-in": ["lock-in", "lock in"],
        "benchmark": ["benchmark"],
        "riskometer": ["riskometer", "very high risk", "moderate risk"],
        "download": ["download", "statement", "capital gains"],
    }
    for key, needles in fact_map.items():
        if key in q and any(n in text for n in needles):
            boosts += 1.5

    # Prefer scheme pages over AMC page when query names a scheme-like term.
    if "amc" not in q and "/amc/" in url:
        boosts -= 0.2

    return base + (0.15 * overlap) + (0.1 * title_overlap) + (0.05 * section_overlap) + boosts


def retrieve_chunks(query: str, config_path: str | Path = "config/app.json", top_k: int | None = None) -> list[dict[str, Any]]:
    config = load_config(config_path)
    cfg_path = Path(config_path)
    project_root = cfg_path.resolve().parent.parent if cfg_path.parent.name == "config" else Path.cwd()

    k = int(top_k or config.get("retrieval", {}).get("top_k", 5))
    model_name = config.get("embedding", {}).get("model_name", "sentence-transformers/all-MiniLM-L6-v2")
    embedder = EmbeddingModel(model_name)
    query_embedding = embedder.embed_query(query)

    _, collection, _, _ = get_chroma_collection(config, project_root, recreate=False)
    # Fetch a slightly larger candidate pool, then rerank with simple lexical/fact heuristics.
    candidate_k = max(k, min(15, k * 3))
    res = collection.query(
        query_embeddings=[query_embedding],
        n_results=candidate_k,
        include=["documents", "metadatas", "distances"],
    )

    docs = (res.get("documents") or [[]])[0]
    metas = (res.get("metadatas") or [[]])[0]
    dists = (res.get("distances") or [[]])[0]

    results: list[dict[str, Any]] = []
    for doc, meta, dist in zip(docs, metas, dists):
        md = meta or {}
        item = {
            "chunk_id": md.get("chunk_id"),
            "source_url": md.get("source_url"),
            "page_title": md.get("page_title"),
            "section": md.get("section"),
            "position": md.get("position"),
            "fetched_at": md.get("fetched_at"),
            "distance": dist,
            "score": (1 - float(dist)) if isinstance(dist, (int, float)) else None,
            "text": doc,
        }
        item["rerank_score"] = _score_chunk(query, item)
        results.append(item)

    results.sort(key=lambda x: (x.get("rerank_score", 0.0), x.get("score") or 0.0), reverse=True)
    return results[:k]
