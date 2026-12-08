from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from src.config import load_config
from src.processing.document_loader import load_documents
from src.utils import ensure_dir, slugify_url


HEADING_KEYWORDS = {
    "overview",
    "fund details",
    "expense ratio",
    "exit load",
    "minimum investment",
    "minimum sip",
    "sip",
    "lock in",
    "lock-in",
    "riskometer",
    "benchmark",
    "fund benchmark",
    "returns",
    "holdings",
    "about",
    "faqs",
    "faq",
    "fund manager",
    "objective",
    "scheme information document(sid)",
}


def _looks_like_heading(line: str) -> bool:
    stripped = line.strip()
    if not stripped:
        return False
    if len(stripped) > 80:
        return False
    lower = stripped.lower().rstrip(":")
    if lower in HEADING_KEYWORDS:
        return True
    # Short label-like lines (common in fund detail blocks)
    if len(stripped) <= 40 and re.fullmatch(r"[A-Za-z0-9&()/%.\- ]+", stripped):
        if stripped.endswith(":"):
            return True
        if any(k in lower for k in ("ratio", "load", "minimum", "lock", "risk", "benchmark", "sip", "nav", "aum")):
            return True
        if stripped.istitle() and len(stripped.split()) <= 6:
            return True
    return False


def _split_long_text(text: str, chunk_size: int, chunk_overlap: int) -> list[str]:
    text = text.strip()
    if len(text) <= chunk_size:
        return [text] if text else []

    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(len(text), start + chunk_size)
        if end < len(text):
            # Try to break on whitespace for readability.
            window_start = max(start + int(chunk_size * 0.6), start + 1)
            split_at = text.rfind(" ", window_start, end)
            if split_at > start:
                end = split_at
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= len(text):
            break
        next_start = end - chunk_overlap
        if next_start <= start:
            next_start = end
        start = next_start
    return chunks


def _section_blocks(text: str) -> list[tuple[str, str]]:
    """Group lines into (section, block_text) using simple heading heuristics."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        return []

    blocks: list[tuple[str, list[str]]] = []
    current_section = "Overview"
    current_lines: list[str] = []

    for line in lines:
        if _looks_like_heading(line):
            # Flush existing block before starting a new section.
            if current_lines:
                blocks.append((current_section, current_lines))
            current_section = line.rstrip(":")
            # Keep the heading/label line in content so facts remain retrievable.
            current_lines = [line]
            continue
        current_lines.append(line)

    if current_lines:
        blocks.append((current_section, current_lines))

    # Merge tiny blocks into previous block to reduce noise.
    merged: list[tuple[str, str]] = []
    for section, block_lines in blocks:
        block_text = "\n".join(block_lines).strip()
        if not block_text:
            continue
        if merged and len(block_text) < 120:
            prev_section, prev_text = merged[-1]
            merged[-1] = (prev_section, f"{prev_text}\n{block_text}".strip())
        else:
            merged.append((section, block_text))

    # If heuristic produced nothing useful, fall back to whole document.
    if not merged:
        return [("Overview", "\n".join(lines))]
    return merged


def chunk_documents(documents: list[dict[str, Any]], config: dict[str, Any]) -> list[dict[str, Any]]:
    chunk_cfg = config.get("chunking", {})
    chunk_size = int(chunk_cfg.get("chunk_size", 800))
    chunk_overlap = int(chunk_cfg.get("chunk_overlap", 120))
    if chunk_overlap >= chunk_size:
        chunk_overlap = max(0, chunk_size // 5)

    all_chunks: list[dict[str, Any]] = []
    for doc in documents:
        source_url = doc["source_url"]
        page_title = doc.get("page_title") or source_url
        fetched_at = doc.get("fetched_at")
        base_slug = slugify_url(source_url)
        blocks = _section_blocks(doc.get("text", ""))

        position = 0
        for section, block_text in blocks:
            pieces = _split_long_text(block_text, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
            for piece in pieces:
                if len(piece.strip()) < 40:
                    continue
                section_slug = re.sub(r"[^a-zA-Z0-9]+", "-", section.lower()).strip("-")[:40] or "section"
                chunk_id = f"{base_slug}__{section_slug}__{position:03d}"
                all_chunks.append(
                    {
                        "chunk_id": chunk_id,
                        "source_url": source_url,
                        "page_title": page_title,
                        "section": section,
                        "position": position,
                        "text": piece.strip(),
                        "char_count": len(piece.strip()),
                        "fetched_at": fetched_at,
                    }
                )
                position += 1

    return all_chunks


def save_chunks_jsonl(chunks: list[dict[str, Any]], output_path: str | Path) -> Path:
    path = Path(output_path)
    ensure_dir(path.parent)
    with path.open("w", encoding="utf-8") as f:
        for chunk in chunks:
            f.write(__import__("json").dumps(chunk, ensure_ascii=False) + "\n")
    return path


def build_chunks(config_path: str | Path = "config/app.json") -> list[dict[str, Any]]:
    config = load_config(config_path)
    cfg_path = Path(config_path)
    project_root = cfg_path.resolve().parent.parent if cfg_path.parent.name == "config" else Path.cwd()
    paths = config.get("paths", {})
    chunks_file = project_root / paths.get("chunks_file", "data/processed/chunks.jsonl")

    docs = load_documents(config_path)
    chunks = chunk_documents(docs, config)
    save_chunks_jsonl(chunks, chunks_file)

    # Summary
    by_source: dict[str, int] = {}
    for c in chunks:
        by_source[c["source_url"]] = by_source.get(c["source_url"], 0) + 1
    print(f"[chunk] Wrote {len(chunks)} chunks -> {chunks_file}")
    for url, count in by_source.items():
        print(f"[chunk] {count} chunks | {url}")
    return chunks


if __name__ == "__main__":
    build_chunks()
