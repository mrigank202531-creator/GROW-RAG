# Groww MF Facts FAQ Assistant (HDFC)

A small facts-only RAG demo that answers mutual fund questions using only 5 approved public Groww pages for HDFC funds. Every answer is grounded in retrieved source content and includes one citation link.

## Scope

**Approved sources only (no internal-link crawling):**
- https://groww.in/mutual-funds/amc/hdfc-mutual-funds
- https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth
- https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth
- https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth
- https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth

**Supported factual questions (examples):** expense ratio, exit load, minimum SIP, lock-in (ELSS), riskometer, benchmark, statement-related facts (only if present in approved sources).

**Not supported:** investment advice/recommendations, buy/sell opinions, performance predictions/comparisons, PII handling.

## Project Structure

```text
project 2/
├── config/                 # App config (URLs, chunking, embedding, Chroma, LLM)
├── data/
│   ├── raw/                # Scraped page snapshots + metadata
│   └── processed/          # Chunks + embedding metadata
├── vectorstore/chroma/     # Persistent ChromaDB index
├── logs/retrieval/         # Retrieval/query logs (PII-masked)
├── src/
│   ├── ingest/             # Scraping/loading
│   ├── processing/         # Document loading, chunking, embedding
│   ├── index/              # ChromaDB store/index build
│   ├── rag/                # Guardrails, retrieval, prompt, LLM, validation
│   └── app/                # CLI and Streamlit UI
├── docs/                   # PRD, architecture, implementation notes
├── .env.example
├── requirements.txt
└── README.md
```

## Setup

### 1. Create environment and install dependencies

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure environment variables

Create `.env` (or copy from `.env.example`) and set your LLM credentials.

Current config is set up for **Gemini** (`config/app.json`):

```env
GEMINI_API_KEY=your_api_key_here
GEMINI_MODEL=gemini-3.5-flash-lite
```

Notes:
- Do not commit `.env`.
- The app reads model/API key env var names from `config/app.json`.
- If LLM credentials are missing, the app falls back to a local extractive response mode (demo fallback).

## Run the Pipeline

Run these from the project root:

```bash
# 1) Scrape the 5 approved pages
python -m src.app.cli ingest

# 2) (Optional) Validate/load scraped documents
python -m src.app.cli load-docs

# 3) Build chunks, embeddings, and Chroma index
python -m src.app.cli build-index
```

You can also run steps separately:

```bash
python -m src.app.cli chunk
python -m src.app.cli embed
```

## Ask Questions (CLI)

```bash
python -m src.app.cli ask "What is the minimum SIP for HDFC Mid Cap Fund Direct Growth?"
```

JSON/debug output:

```bash
python -m src.app.cli ask "What is the expense ratio of HDFC Large Cap Fund Direct Growth?" --json
```

## Run the Tiny UI

```bash
python -m src.app.cli run-ui
```

The UI includes:
- Welcome line
- 3 example questions
- Input box + answer display
- Visible disclaimer: `Facts-only. No investment advice.`
- One clickable citation link per answer

## How It Works (RAG Flow)

1. **Scrape** approved Groww pages only (`data/raw/`)
2. **Load & chunk** extracted text (`data/processed/chunks.jsonl`)
3. **Embed** chunks with `sentence-transformers/all-MiniLM-L6-v2`
4. **Store** vectors in ChromaDB (`vectorstore/chroma/`)
5. **Retrieve** top-k relevant chunks for a user query
6. **Generate/validate** a facts-only answer with one citation and freshness line

## Guardrails

- Refuses advice/recommendation questions (no buy/sell guidance)
- Refuses performance prediction/comparison requests
- Detects and avoids storing/echoing PII (e.g., PAN/Aadhaar/phone/email/OTP patterns)
- Uses approved sources only
- Validates response format (one citation, <= 3 sentences, includes `Last updated from sources: ...`)

## Artifacts

- `data/raw/metadata.json` - scrape metadata per page
- `data/raw/pages/*.html` / `*.txt` - raw snapshots and extracted text
- `data/processed/chunks.jsonl` - chunked records
- `data/processed/embeddings_meta.jsonl` - embedding metadata
- `vectorstore/chroma/` - ChromaDB persistence
- `logs/retrieval/` - query/retrieval logs

## Known Limits

- Corpus is limited to the 5 approved pages.
- Page markup/content changes on Groww may affect extraction quality.
- Local extractive fallback is simpler than full LLM-generated phrasing.
- Some page facts may not be present in the extracted text depending on page structure.

## Disclaimer

`Facts-only. No investment advice.` This project is for informational/demo purposes and should not be used as investment advice.