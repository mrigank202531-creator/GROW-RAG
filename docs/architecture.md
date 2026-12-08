# Architecture Document

## 1. Purpose
This document describes the architecture for the **Groww MF Facts FAQ Assistant (HDFC)**, a small facts-only RAG demo. It translates the requirements in `PRD.md` into a concrete system design covering ingestion, indexing, retrieval, answer generation, guardrails, and UI.

## 2. Architecture Goals
- **Facts-only grounding:** Answers must be based only on retrieved content from approved sources.
- **Traceability:** Every answer includes exactly one citation link; each RAG stage stores inspectable artifacts.
- **Safety:** Refuse advice/opinion/performance/PII requests with a polite facts-only response.
- **Simplicity:** Small-corpus, local/demo-friendly implementation.
- **Configurability:** Source URLs, chunking, embedding, vector DB, and LLM settings are config-driven.

## 3. Scope (Architectural)
### In scope
- 5 approved Groww pages (HDFC AMC + 4 schemes) as the only knowledge corpus.
- Phase-wise offline pipeline: load -> chunk -> embed -> index.
- Online query pipeline: query -> retrieve -> generate grounded answer -> cite/refuse.
- Tiny UI for chat-style Q&A.

### Out of scope
- Crawling beyond the 5 approved URLs.
- Investment advice, performance comparisons, return calculations.
- User accounts, personalization, or PII storage.

## 4. High-Level Architecture

```mermaid
flowchart LR
    subgraph Approved Sources
        S1[Groww HDFC AMC page]
        S2[HDFC Large Cap page]
        S3[HDFC Flexi Cap page]
        S4[HDFC ELSS page]
        S5[HDFC Mid Cap page]
    end

    subgraph Offline Pipeline
        L[1. Data Loader] --> C[2. Chunker]
        C --> E[3. Embedder\nall-MiniLM-L6-v2]
        E --> I[4. ChromaDB Index]
    end

    subgraph Online Pipeline
        U[User Query\nTiny UI] --> G[Guardrails\nIntent/PII checks]
        G -->|Allowed factual query| QE[Query Embedder\nsame model]
        QE --> R[Retriever\nTop-k from ChromaDB]
        R --> P[Prompt Builder\ncontext + rules]
        P --> M[LLM\nconfigurable provider/model]
        M --> V[Response Validator\ncitation/length/freshness]
        G -->|Advice/PII/perf request| RF[Safe Refusal Response]
        RF --> V
        V --> A[Answer + 1 Citation\n+ Last updated line]
    end

    S1 --> L
    S2 --> L
    S3 --> L
    S4 --> L
    S5 --> L
    I --> R
```

## 5. Components

### 5.1 Config Manager
- **Responsibility:** Load and validate runtime configuration from a config file and `.env`.
- **Inputs:** `config.*` (YAML/JSON), `.env`.
- **Outputs:** Typed config object used by all stages.
- **Key settings:** approved URLs, chunking params, embedding model, ChromaDB path/collection, retrieval `top_k`, LLM provider/model, API key env var names.

### 5.2 Data Loader (Phase 1)
- **Responsibility:** Fetch the 5 approved URLs only and extract page content.
- **Behavior:**
  - Uses a canonical URL allowlist from config (no link-follow crawling).
  - Captures raw HTML/text snapshot and extracted text.
  - Records metadata: source URL, page title, fetch timestamp, HTTP status, extractor version.
- **Output artifacts:** `data/raw/` (snapshots + metadata JSON).

### 5.3 Chunker (Phase 2)
- **Responsibility:** Split extracted content into retrieval-friendly chunks.
- **Strategy:** Config-driven; selected based on page structure (e.g., heading/section-aware with size overlap fallback).
- **Chunk metadata:** `chunk_id`, `source_url`, `page_title`, `section`, `position`, `text`, `char_count`, `fetched_at`.
- **Output artifacts:** `data/processed/chunks.jsonl` (or equivalent).

### 5.4 Embedder (Phase 3)
- **Responsibility:** Convert chunks and queries into vectors.
- **Model:** `sentence-transformers/all-MiniLM-L6-v2` (same for ingestion and retrieval).
- **Behavior:** Batch embedding for chunks; single-vector embedding for queries.
- **Output artifacts:** embedding metadata/logs (e.g., `data/processed/embeddings_meta.jsonl`) and vectors stored in ChromaDB.

### 5.5 Vector Store / Index (ChromaDB)
- **Responsibility:** Persist and query chunk embeddings.
- **Implementation:** ChromaDB persistent collection (configurable path/name).
- **Stored fields:** vector, document text, metadata (`source_url`, `page_title`, `section`, `chunk_id`, `fetched_at`).
- **Output artifacts:** `vectorstore/chroma/` persistence directory.

### 5.6 Retriever
- **Responsibility:** Return top-k relevant chunks for a user query.
- **Behavior:**
  - Embeds query using the same model.
  - Queries ChromaDB with `top_k` from config.
  - Returns chunks + similarity scores + metadata.
- **Optional debug artifact:** `logs/retrieval/*.json` (query, results, selected source).

### 5.7 Guardrails / Intent Classifier
- **Responsibility:** Enforce safety and scope before/after generation.
- **Checks:**
  - **Advice/opinion intent:** "should I buy/sell", recommendations, portfolio suitability -> refuse.
  - **Performance/returns intent:** comparisons, return calculations/claims -> refuse or factsheet-only safe response (no computation).
  - **PII detection:** PAN/Aadhaar/account/OTP/email/phone patterns -> do not store/process; respond with privacy-safe message.
  - **Out-of-scope/non-factual:** respond with facts-only scope message when not answerable from corpus.
- **Output:** `allow` (with query) or `refuse` (with refusal template + educational link).

### 5.8 Prompt Builder + LLM Answer Generator
- **Responsibility:** Produce a concise, grounded factual answer.
- **Prompt rules:**
  - Use only provided retrieved context.
  - No advice, no performance claims, no speculation.
  - Max 3 sentences.
  - Include `Last updated from sources: <date>`.
  - Include exactly one citation link (selected from retrieved source metadata).
- **LLM providers (configurable):** Groq, Gemini, OpenAI, Anthropic, Mistral.
- **Secrets:** API keys from `.env`; model name from `.env`/config.

### 5.9 Response Validator
- **Responsibility:** Final policy checks before displaying output.
- **Validations:**
  - Exactly one citation link present.
  - Citation URL is in the approved allowlist.
  - Answer length <= 3 sentences.
  - Contains `Last updated from sources:`.
  - No disallowed advice/performance/PII-echo patterns.
- **Fallback:** If validation fails, return a safe fallback message citing an approved source.

### 5.10 Tiny UI
- **Responsibility:** Minimal user interaction surface.
- **Elements:**
  - Welcome line
  - 3 example questions
  - Chat/input box and answer display
  - Persistent note: `Facts-only. No investment advice.`
- **Display:** Answer text + one clickable citation link.

## 6. Phase-wise Data Flow & Artifacts

| Phase | Input | Process | Output Artifact | Purpose |
|---|---|---|---|---|
| 1. Data Loading | 5 approved URLs | Fetch + extract + normalize text | `data/raw/*.html`/`*.txt`, `data/raw/metadata.json` | Reproducible source snapshot |
| 2. Chunking | Raw extracted text | Structure-aware chunking with metadata | `data/processed/chunks.jsonl` | Retrieval units |
| 3. Embedding | Chunks | `all-MiniLM-L6-v2` embedding | `data/processed/embeddings_meta.jsonl` (+ DB vectors) | Traceable vectorization |
| 4. Vector Indexing | Embeddings + metadata | Upsert into ChromaDB | `vectorstore/chroma/` | Similarity search |
| 5. Retrieval + Generation | User query | Embed query, retrieve top-k, LLM answer | `logs/retrieval/*.json` (optional), UI response | Grounded answer with citation |

## 7. Runtime Query Sequence

```mermaid
sequenceDiagram
    participant User
    participant UI
    participant Guardrails
    participant Retriever
    participant ChromaDB
    participant LLM
    participant Validator

    User->>UI: Ask question
    UI->>Guardrails: Validate intent / PII
    alt Advice/PII/performance request
        Guardrails-->>UI: Safe refusal + educational link
        UI-->>User: Refusal (1 citation link, freshness line)
    else Allowed factual query
        Guardrails->>Retriever: Clean factual query
        Retriever->>ChromaDB: Query embedding (top-k)
        ChromaDB-->>Retriever: Relevant chunks + metadata
        Retriever->>LLM: Grounded prompt (context + rules)
        LLM-->>Validator: Draft answer
        Validator-->>UI: Validated answer (or safe fallback)
        UI-->>User: Answer + 1 citation + freshness line
    end
```

## 8. Data Model (Metadata)
### 8.1 Raw page record
- `source_url` (string, allowlisted)
- `page_title` (string)
- `fetched_at` (ISO timestamp)
- `http_status` (int)
- `content_path` (string)
- `content_hash` (string, optional)

### 8.2 Chunk record
- `chunk_id` (string, stable)
- `source_url` (string)
- `page_title` (string)
- `section` (string, optional)
- `position` (int)
- `text` (string)
- `fetched_at` (ISO timestamp)

### 8.3 Retrieval/result record (optional log)
- `query` (string; PII-redacted if needed)
- `timestamp` (ISO timestamp)
- `top_k` (int)
- `retrieved[]` (`chunk_id`, `source_url`, `score`, `text_preview`)
- `selected_citation_url` (string)
- `response` (string)

## 9. Configuration

### 9.1 Config file (example keys)
```yaml
sources:
  allowed_urls:
    - https://groww.in/mutual-funds/amc/hdfc-mutual-funds
    - https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth
    - https://groww.in/mutual-funds/hdfc-flexi-cap-direct-plan-growth
    - https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth
    - https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth

chunking:
  strategy: heading_or_fixed
  chunk_size: 800
  chunk_overlap: 120

embedding:
  model_name: sentence-transformers/all-MiniLM-L6-v2

vector_db:
  provider: chromadb
  persist_dir: ./vectorstore/chroma
  collection_name: groww_hdfc_mf_faq

retrieval:
  top_k: 5

llm:
  provider: groq
  model_env: GROQ_MODEL
  api_key_env: GROQ_API_KEY
  temperature: 0.1
  max_tokens: 300
```

### 9.2 Environment variables (`.env`)
- `GROQ_API_KEY=...`
- `GROQ_MODEL=...` (set to the exact approved model name)
- Optional keys for other providers (e.g., `OPENAI_API_KEY`, `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, `MISTRAL_API_KEY`)

**Note:** No secrets are hardcoded. Config selects provider/model; `.env` supplies secrets and environment-specific model names.

## 10. Guardrails & Policy Enforcement
- **Source allowlist:** Loader and validator only accept the 5 approved URLs.
- **Single-citation rule:** Post-generation validator enforces exactly one citation link.
- **No-advice rule:** Intent rules + prompt instructions + output validation.
- **No-PII rule:** Input pattern checks; do not persist raw PII; return privacy-safe response.
- **No-performance-claims rule:** Block return calculations/comparisons; suggest official source/factsheet link when relevant.
- **Brevity/freshness rule:** Max 3 sentences and `Last updated from sources:` line required.

## 11. Observability & Debuggability
- Stage-wise artifacts make the pipeline inspectable (raw -> chunks -> embeddings metadata -> vector index).
- Retrieval logs (optional) capture query, top chunks, scores, and selected citation.
- Config and model/provider selection are explicit for reproducible runs.
- Errors are categorized by stage (load/chunk/embed/index/retrieve/generate/validate).

## 12. Deployment / Runtime (Demo)
- **Mode:** Local single-process app (CLI/notebook/web UI) is sufficient.
- **Runtime dependencies:** Python environment, sentence-transformers model, ChromaDB local persistence, LLM API access (for selected provider).
- **Typical run order:**
  1. `ingest` (load pages)
  2. `build-index` (chunk + embed + upsert)
  3. `run-ui` / `ask` (query assistant)

## 13. Key Design Decisions & Tradeoffs
- **Small fixed corpus:** Improves reliability and makes citation control easier, but limits coverage to 5 pages.
- **ChromaDB local persistence:** Simple for demo and reproducible; not optimized for large-scale multi-user workloads.
- **Single citation per answer:** Meets requirement and simplifies trust model, but some answers may draw from multiple chunks on the same page (citation still points to that page).
- **Rule-based guardrails + prompt constraints:** Lightweight and transparent; may need refinement for edge-case phrasing.

## 14. Future Enhancements (Post-MVP)
- Add automated evaluation suite for factuality, refusal accuracy, and citation compliance.
- Add better section-aware parsing per page template.
- Add support for more approved AMC pages via config (while preserving source policy).
- Add structured answer templates per query type (expense ratio, exit load, SIP, etc.).