from __future__ import annotations

from pathlib import Path
from typing import Any

from src.config import load_config
from src.utils import read_json


REQUIRED_METADATA_FIELDS = ("source_url", "page_title", "fetched_at")


def _resolve_path(path_str: str | None, base_dir: Path) -> Path | None:
    if not path_str:
        return None
    p = Path(path_str)
    if not p.is_absolute():
        p = base_dir / p
    return p


def load_documents(config_path: str | Path = "config/app.json") -> list[dict[str, Any]]:
    """Load scraped page documents from data/raw for downstream chunking.

    Reads metadata.json, validates records, loads extracted text files, and returns
    in-memory document records. Failed/invalid scrape records are skipped with a warning.
    """
    config = load_config(config_path)
    project_root = Path(config_path).resolve().parent.parent if Path(config_path).name else Path.cwd()
    # If config is passed as config/app.json, project root is its parent dir's parent.
    cfg_path = Path(config_path)
    if cfg_path.parent.name == "config":
        project_root = cfg_path.resolve().parent.parent
    else:
        project_root = Path.cwd()

    paths = config.get("paths", {})
    metadata_path = _resolve_path(paths.get("raw_metadata_file", "data/raw/metadata.json"), project_root)
    assert metadata_path is not None

    if not metadata_path.exists():
        raise FileNotFoundError(f"Metadata file not found: {metadata_path}. Run ingest first.")

    metadata = read_json(metadata_path)
    if not isinstance(metadata, list):
        raise ValueError("metadata.json must contain a list of page records")

    documents: list[dict[str, Any]] = []
    for i, record in enumerate(metadata):
        if not isinstance(record, dict):
            print(f"[load-docs] Skipping record {i}: not an object")
            continue

        # Skip failed scrape records explicitly.
        if record.get("error"):
            print(f"[load-docs] Skipping failed record: {record.get('source_url')} ({record.get('error')})")
            continue

        missing = [f for f in REQUIRED_METADATA_FIELDS if not record.get(f)]
        if missing:
            print(f"[load-docs] Skipping record {i} missing fields {missing}: {record.get('source_url')}")
            continue

        text_path = _resolve_path(record.get("text_path"), project_root)
        if text_path is None or not text_path.exists():
            # Fallback: try loading extracted text from HTML content path is not supported here.
            print(f"[load-docs] Skipping record {i}: text file not found ({record.get('text_path')})")
            continue

        text = text_path.read_text(encoding="utf-8").strip()
        if not text:
            print(f"[load-docs] Skipping record {i}: empty text ({record.get('source_url')})")
            continue

        doc = {
            "source_url": record["source_url"],
            "page_title": record["page_title"],
            "fetched_at": record["fetched_at"],
            "text_path": str(text_path.as_posix()),
            "content_path": record.get("content_path"),
            "http_status": record.get("http_status"),
            "char_count": len(text),
            "text": text,
        }
        documents.append(doc)
        print(f"[load-docs] Loaded: {doc['page_title']} ({doc['char_count']} chars)")

    print(f"[load-docs] Loaded {len(documents)} document(s) from {metadata_path}")
    return documents


if __name__ == "__main__":
    load_documents()
