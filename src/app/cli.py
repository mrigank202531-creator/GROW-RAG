from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from src.index.chroma_store import build_chroma_index
from src.ingest.loader import scrape_allowed_pages
from src.processing.chunker import build_chunks
from src.processing.document_loader import load_documents
from src.processing.embedder import build_embeddings
from src.rag.query_pipeline import answer_query


def main() -> None:
    parser = argparse.ArgumentParser(description="Groww MF FAQ assistant pipeline CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("ingest", help="Scrape the 5 approved Groww pages into data/raw")
    sub.add_parser("load-docs", help="Load scraped raw documents and validate them for chunking")
    sub.add_parser("chunk", help="Load scraped documents and create chunk artifacts")
    sub.add_parser("embed", help="Generate embeddings for chunks and save embedding metadata")

    p_index = sub.add_parser("build-index", help="Chunk embeddings + store vectors in ChromaDB")
    p_index.add_argument("--no-rebuild", action="store_true", help="Do not delete/recreate collection before upsert")

    p_ask = sub.add_parser("ask", help="Ask a factual question using retrieval pipeline")
    p_ask.add_argument("question", help="Question to ask")
    p_ask.add_argument("--json", action="store_true", help="Print full JSON response including retrieval/validation")

    sub.add_parser("run-ui", help="Launch the Streamlit UI")

    args = parser.parse_args()
    if args.command == "ingest":
        scrape_allowed_pages()
    elif args.command == "load-docs":
        docs = load_documents()
        for doc in docs:
            print(f"- {doc['page_title']} | {doc['source_url']} | {doc['char_count']} chars")
    elif args.command == "chunk":
        chunks = build_chunks()
        print(f"Total chunks: {len(chunks)}")
    elif args.command == "embed":
        result = build_embeddings()
        print(json.dumps({
            "model_name": result["model_name"],
            "embedding_dim": result["embedding_dim"],
            "count": result["count"],
            "embeddings_meta_file": result["embeddings_meta_file"],
        }, indent=2))
    elif args.command == "build-index":
        result = build_chroma_index(rebuild=not args.no_rebuild)
        print(json.dumps(result, indent=2))
    elif args.command == "ask":
        result = answer_query(args.question)
        if args.json:
            print(json.dumps(result, indent=2, ensure_ascii=False))
        else:
            print(result["answer"])
    elif args.command == "run-ui":
        ui_path = Path(__file__).with_name("ui.py")
        cmd = [sys.executable, "-m", "streamlit", "run", str(ui_path)]
        raise SystemExit(subprocess.call(cmd))


if __name__ == "__main__":
    main()
