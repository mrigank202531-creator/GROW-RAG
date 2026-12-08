from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from src.config import load_config
from src.processing.embedder import EmbeddingModel, load_chunks
from src.utils import ensure_dir, now_iso


def _project_root(config_path: str | Path) -> Path:
    cfg_path = Path(config_path)
    if cfg_path.parent.name == "config":
        return cfg_path.resolve().parent.parent
    return Path.cwd()


def get_chroma_collection(config: dict[str, Any], project_root: Path, *, recreate: bool = False):
    try:
        import chromadb  # type: ignore
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError("chromadb is required for vector storage. Install dependencies from requirements.txt.") from exc

    vdb = config.get("vector_db", {})
    persist_dir = project_root / vdb.get("persist_dir", "vectorstore/chroma")
    collection_name = vdb.get("collection_name", "groww_hdfc_mf_faq")
    ensure_dir(persist_dir)

    client = chromadb.PersistentClient(path=str(persist_dir))
    if recreate:
        try:
            client.delete_collection(collection_name)
        except Exception:
            pass
    collection = client.get_or_create_collection(name=collection_name)
    return client, collection, persist_dir, collection_name


def build_chroma_index(config_path: str | Path = "config/app.json", *, rebuild: bool = True) -> dict[str, Any]:
    """Embed chunks and upsert them into a persistent ChromaDB collection."""
    config = load_config(config_path)
    project_root = _project_root(config_path)
    paths = config.get("paths", {})
    chunks_file = project_root / paths.get("chunks_file", "data/processed/chunks.jsonl")
    embeddings_meta_file = project_root / paths.get("embeddings_meta_file", "data/processed/embeddings_meta.jsonl")

    chunks = load_chunks(chunks_file)
    model_name = config.get("embedding", {}).get("model_name", "sentence-transformers/all-MiniLM-L6-v2")
    embedder = EmbeddingModel(model_name)
    vectors = embedder.embed_texts([c["text"] for c in chunks], batch_size=32)
    if len(vectors) != len(chunks):
        raise RuntimeError(f"Embedding count mismatch: {len(vectors)} vectors for {len(chunks)} chunks")

    dim = len(vectors[0]) if vectors else 0
    embedded_at = now_iso()

    # Save embedding metadata (traceability) as part of indexing.
    ensure_dir(embeddings_meta_file.parent)
    with embeddings_meta_file.open("w", encoding="utf-8") as f:
        for chunk in chunks:
            f.write(
                json.dumps(
                    {
                        "chunk_id": chunk["chunk_id"],
                        "source_url": chunk["source_url"],
                        "page_title": chunk.get("page_title"),
                        "section": chunk.get("section"),
                        "position": chunk.get("position"),
                        "model_name": model_name,
                        "embedding_dim": dim,
                        "embedded_at": embedded_at,
                        "char_count": chunk.get("char_count", len(chunk.get("text", ""))),
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )

    _, collection, persist_dir, collection_name = get_chroma_collection(config, project_root, recreate=rebuild)

    ids = [c["chunk_id"] for c in chunks]
    documents = [c["text"] for c in chunks]
    metadatas = [
        {
            "chunk_id": c["chunk_id"],
            "source_url": c["source_url"],
            "page_title": c.get("page_title"),
            "section": c.get("section"),
            "position": c.get("position"),
            "fetched_at": c.get("fetched_at"),
            "char_count": c.get("char_count", len(c.get("text", ""))),
        }
        for c in chunks
    ]

    # Upsert in batches for reliability.
    batch_size = 100
    for i in range(0, len(chunks), batch_size):
        collection.upsert(
            ids=ids[i : i + batch_size],
            documents=documents[i : i + batch_size],
            metadatas=metadatas[i : i + batch_size],
            embeddings=vectors[i : i + batch_size],
        )

    count = collection.count()
    print(f"[index] Chroma collection: {collection_name}")
    print(f"[index] Persist dir: {persist_dir}")
    print(f"[index] Upserted {len(chunks)} chunks (collection count={count})")
    print(f"[index] Embedding metadata -> {embeddings_meta_file}")
    return {
        "collection_name": collection_name,
        "persist_dir": str(persist_dir),
        "count": count,
        "upserted": len(chunks),
        "model_name": model_name,
        "embedding_dim": dim,
    }


if __name__ == "__main__":
    build_chroma_index()
