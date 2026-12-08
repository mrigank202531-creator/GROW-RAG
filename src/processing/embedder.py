from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from src.config import load_config
from src.utils import ensure_dir, now_iso


_MODEL_CACHE: dict[str, Any] = {}


class EmbeddingModel:
    """Lazy-loaded sentence-transformers embedding model wrapper."""

    def __init__(self, model_name: str):
        self.model_name = model_name
        self._model = None

    def _load(self):
        if self._model is None:
            cached = _MODEL_CACHE.get(self.model_name)
            if cached is not None:
                self._model = cached
                return self._model
            try:
                from sentence_transformers import SentenceTransformer  # type: ignore
            except Exception as exc:  # noqa: BLE001
                raise RuntimeError(
                    "sentence-transformers is required for embeddings. Install dependencies from requirements.txt."
                ) from exc
            self._model = SentenceTransformer(self.model_name)
            _MODEL_CACHE[self.model_name] = self._model
        return self._model

    def embed_texts(self, texts: list[str], batch_size: int = 32) -> list[list[float]]:
        if not texts:
            return []
        model = self._load()
        vectors = model.encode(
            texts,
            batch_size=batch_size,
            show_progress_bar=False,
            normalize_embeddings=True,
        )
        return [v.tolist() if hasattr(v, "tolist") else list(v) for v in vectors]

    def embed_query(self, query: str) -> list[float]:
        return self.embed_texts([query], batch_size=1)[0]


def load_chunks(chunks_file: str | Path) -> list[dict[str, Any]]:
    path = Path(chunks_file)
    if not path.exists():
        raise FileNotFoundError(f"Chunks file not found: {path}. Run chunking first.")
    chunks: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            chunks.append(json.loads(line))
    if not chunks:
        raise ValueError(f"No chunks found in {path}")
    return chunks


def build_embeddings(config_path: str | Path = "config/app.json") -> dict[str, Any]:
    """Generate embeddings for chunk records and save embedding metadata."""
    config = load_config(config_path)
    cfg_path = Path(config_path)
    project_root = cfg_path.resolve().parent.parent if cfg_path.parent.name == "config" else Path.cwd()
    paths = config.get("paths", {})
    chunks_file = project_root / paths.get("chunks_file", "data/processed/chunks.jsonl")
    embeddings_meta_file = project_root / paths.get("embeddings_meta_file", "data/processed/embeddings_meta.jsonl")

    model_name = config.get("embedding", {}).get("model_name", "sentence-transformers/all-MiniLM-L6-v2")
    chunks = load_chunks(chunks_file)
    texts = [c["text"] for c in chunks]

    embedder = EmbeddingModel(model_name)
    vectors = embedder.embed_texts(texts, batch_size=32)
    if len(vectors) != len(chunks):
        raise RuntimeError(f"Embedding count mismatch: {len(vectors)} vectors for {len(chunks)} chunks")

    dim = len(vectors[0]) if vectors else 0
    ensure_dir(embeddings_meta_file.parent)
    embedded_at = now_iso()

    meta_rows: list[dict[str, Any]] = []
    with embeddings_meta_file.open("w", encoding="utf-8") as f:
        for chunk, vector in zip(chunks, vectors):
            row = {
                "chunk_id": chunk["chunk_id"],
                "source_url": chunk["source_url"],
                "page_title": chunk.get("page_title"),
                "section": chunk.get("section"),
                "position": chunk.get("position"),
                "model_name": model_name,
                "embedding_dim": dim,
                "embedded_at": embedded_at,
                "char_count": chunk.get("char_count", len(chunk.get("text", ""))),
            }
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            meta_rows.append(row)

    print(f"[embed] Model: {model_name}")
    print(f"[embed] Embedded {len(vectors)} chunks (dim={dim})")
    print(f"[embed] Wrote metadata -> {embeddings_meta_file}")

    return {
        "model_name": model_name,
        "embedding_dim": dim,
        "count": len(vectors),
        "chunks_file": str(chunks_file),
        "embeddings_meta_file": str(embeddings_meta_file),
        "chunks": chunks,
        "vectors": vectors,
        "metadata_rows": meta_rows,
    }


if __name__ == "__main__":
    build_embeddings()
