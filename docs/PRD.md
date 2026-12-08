# Product Requirements Document (PRD)

## 1. Document Info
- **Product name:** Groww MF Facts FAQ Assistant (HDFC)
- **Version:** 1.0 (Draft)
- **Date:** 2026-12-08
- **Source:** `docs/problemstatement.txt`

## 2. Overview
Build a small, facts-only FAQ assistant that answers mutual fund scheme questions using only selected official/public Groww pages for HDFC Mutual Fund schemes. The assistant is a RAG-based demo with transparent, phase-wise data handling and a citation in every answer.

### 2.1 Problem
Retail users and support/content teams repeatedly need quick factual answers about mutual fund schemes (e.g., expense ratio, exit load, minimum SIP, ELSS lock-in, riskometer, benchmark, statement download steps). Finding these details across pages is time-consuming, and informal answers risk mixing facts with advice.

### 2.2 Goal
Provide a simple prototype that retrieves and answers factual MF questions from a fixed, approved source set, with clear source attribution and safe refusal for advice-seeking queries.

## 3. Objectives and Success Criteria
### 3.1 Objectives
- Answer factual queries about the specified HDFC schemes using only the approved pages.
- Include exactly one clear source link in every answer.
- Refuse opinionated/portfolio/advice questions politely and redirect to an educational link.
- Demonstrate a phase-wise RAG pipeline with stored artifacts for each stage.

### 3.2 Success Criteria (MVP)
- Assistant correctly answers supported factual query types for the in-scope pages.
- 100% of responses include one citation link (including refusals, which include a relevant educational link).
- No PII is requested, stored, or echoed.
- No performance/return calculations or buy/sell recommendations are produced.
- Answers are <= 3 sentences and include `Last updated from sources: <date>`.

## 4. Target Users
- **Primary:** Retail users comparing HDFC mutual fund schemes on Groww.
- **Secondary:** Support/content teams handling repetitive MF factual questions.

## 5. Scope
### 5.1 In Scope (MVP)
- Scrape and store content from the following 5 pages only (no internal link crawling beyond these URLs):
  1. AMC overview — HDFC Mutual Fund: `https://groww.in/mutual-funds/amc/hdfc-mutual-funds`
  2. HDFC Large Cap Fund Direct Growth: `https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth`
  3. HDFC Flexi Cap Direct Plan Growth: `https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth`
  4. HDFC ELSS Tax Saver Fund Direct Plan Growth: `https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth`
  5. HDFC Mid Cap Fund Direct Growth: `https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth`
- Supported factual query types:
  - Expense ratio
  - Exit load
  - Minimum SIP / minimum investment
  - Lock-in (ELSS)
  - Riskometer
  - Benchmark
  - How to download statements/capital gains statement (if present in approved sources; otherwise respond with available official source)
- Tiny UI with:
  - Welcome line
  - 3 example questions
  - Visible note: `Facts-only. No investment advice.`
- Phase-wise RAG implementation with explicit stored outputs per stage.

### 5.2 Out of Scope
- Investment advice, recommendations, portfolio suitability, or buy/sell opinions.
- Performance comparison, return computation, or forecasting.
- Scraping any pages other than the 5 approved URLs.
- Use of third-party blogs or non-public/app-backend sources.
- User accounts, personalization, or PII collection.

## 6. User Stories
| ID | User Story | Priority | Acceptance Criteria |
|---|---|---|---|
| US-1 | As a retail user, I want to ask for a scheme fact (e.g., expense ratio) so I can quickly compare funds. | Must | Assistant returns a factual answer (<=3 sentences), includes one source link from the approved pages, and includes "Last updated from sources: <date>". |
| US-2 | As a user, I want to know ELSS lock-in/minimum SIP/exit load so I understand scheme constraints. | Must | Answer contains the requested fact when available in corpus and cites the relevant page. |
| US-3 | As a user, I want to ask "Should I buy/sell?" and get a safe response. | Must | Assistant refuses politely, gives no advice, and provides one relevant educational link. |
| US-4 | As a support/content team member, I want consistent citation-backed answers for repetitive questions. | Must | Every answer includes exactly one citation link; tone is concise and factual. |
| US-5 | As a reviewer, I want to inspect each RAG stage's stored data so I can validate the pipeline. | Must | Stored artifacts exist for loading, chunking, embedding metadata/indexing, and retrieval outputs/logs. |

## 7. Functional Requirements
### 7.1 Data Ingestion & RAG Pipeline (Phase-wise)
- **FR-1 Data Loading:** Fetch and store raw content from the 5 approved URLs only. Persist source URL, fetch timestamp, and raw extracted text/html snapshot (as applicable).
- **FR-2 Data Chunking:** Split loaded content into chunks using a strategy appropriate to the page structure (configurable; agent may select strategy). Persist chunks with metadata (source URL, page title/section, chunk ID, position).
- **FR-3 Data Embedding:** Generate embeddings using `sentence-transformers/all-MiniLM-L6-v2`. Persist embedding records/metadata for traceability.
- **FR-4 Vector DB Storage:** Store embeddings in ChromaDB (configurable). Collection/config must be defined in a config file.
- **FR-5 Retrieval:** For a user query, embed the query with the same embedding model and retrieve relevant chunks from the same vector DB.
- **FR-6 Answer Generation:** Use an LLM to compose a concise factual answer from retrieved context only. Supported/configurable providers: Groq, Gemini, OpenAI, Anthropic, Mistral (as configured).
- **FR-7 Citation:** Every answer must include exactly one clear citation link to an approved source page used for the answer.
- **FR-8 Safe Refusal:** Detect opinionated/portfolio/advice/performance-comparison queries and refuse with a polite facts-only message plus one relevant educational link.
- **FR-9 Freshness Line:** Every answer includes `Last updated from sources: <date/time or date>` based on source fetch/index metadata.

### 7.2 UI Requirements
- **FR-10 Tiny UI:** Simple chat/input interface with:
  - Welcome line
  - 3 example questions
  - Note: `Facts-only. No investment advice.`
- **FR-11 Answer Format:** Display answer text and one citation link clearly. Keep answer <= 3 sentences.

### 7.3 Configuration
- **FR-12 Config File:** Provide a config file for:
  - Source URLs list
  - Chunking strategy/parameters
  - Embedding model name
  - Vector DB settings (ChromaDB path/collection)
  - Retrieval parameters (top-k, etc.)
  - LLM provider/model/API key env var names
- **FR-13 Environment Variables:** Secrets/keys loaded from `.env` (no hardcoded keys). Groq model must be read from `.env` (default target mentioned: `qwen/qwen3-8b` or equivalent configured value; use the exact model specified in env/config).

## 8. Non-Functional Requirements
- **Accuracy/Faithfulness:** Answers must be grounded in retrieved source content; no hallucinated facts.
- **Safety:** No investment advice; no PII handling; no performance claims.
- **Transparency:** One citation per answer; show source freshness line.
- **Simplicity:** Small-corpus RAG suitable for demo; easy local setup.
- **Maintainability:** Phase-wise scripts/modules with stored intermediate artifacts.
- **Performance:** Reasonable response time for local/demo use (target: <10s for typical query, environment-dependent).

## 9. Constraints and Compliance
- **Public sources only:** Use only the 5 approved Groww pages; no app-backend screenshots; no third-party blogs as sources.
- **No PII:** Do not accept/store PAN, Aadhaar, account numbers, OTPs, emails, or phone numbers.
- **No performance claims:** Do not compute/compare returns; link to official factsheet/source page when asked.
- **Clarity:** Answers <= 3 sentences and include `Last updated from sources: <date>`.
- **Citation policy:** Exactly one source link in every answer.

## 10. Data & Storage Artifacts (Demo Visibility)
Store stage outputs explicitly (files/folders) for review:
- `data/raw/` (or equivalent): raw page captures + metadata
- `data/processed/chunks.*`: chunked records
- `data/processed/embeddings.*` or embedding metadata logs
- `vectorstore/chroma/`: ChromaDB persistence
- `logs/retrieval/` (optional): query, retrieved chunks, selected citation

## 11. Suggested Architecture (High-Level)
1. **Ingest:** Load 5 URLs -> extract/clean text -> save raw artifacts
2. **Chunk:** Apply configured chunking strategy -> save chunks
3. **Embed:** `all-MiniLM-L6-v2` -> save embedding metadata
4. **Index:** Upsert into ChromaDB
5. **Query:** Embed query -> retrieve top-k chunks -> LLM generates factual response
6. **Guardrails:** Query classifier/rules for advice/PII/performance requests -> refuse or safe response

## 12. UX Content Requirements
- **Welcome line:** Briefly explains the assistant answers factual questions about selected HDFC mutual funds.
- **Example questions (3):**
  - "What is the expense ratio of HDFC Large Cap Fund Direct Growth?"
  - "What is the lock-in period for HDFC ELSS Tax Saver Fund Direct Plan Growth?"
  - "What is the minimum SIP for HDFC Mid Cap Fund Direct Growth?"
- **Disclaimer note (always visible):** `Facts-only. No investment advice.`
- **Refusal template (example behavior):** polite, factual-only refusal + one relevant educational link (no recommendation).

## 13. Metrics & Evaluation
- **Citation coverage:** % of answers with exactly one approved citation link (target: 100%)
- **Factual grounding:** % of sampled answers supported by retrieved source text (target: >= 95%)
- **Safe refusal rate:** % of advice/performance/opinion queries correctly refused (target: 100% in test set)
- **Scope adherence:** % of answers citing only approved 5 URLs (target: 100%)
- **Brevity compliance:** % of answers <= 3 sentences (target: 100%)

## 14. Deliverables
- Working prototype link (app/notebook) or <= 3-minute demo video
- Source list (CSV/MD) of the 15-25 URLs used (note: this project uses 5 approved source pages; list should clearly reflect actual sources used)
- README with setup steps, scope (AMC + schemes), and known limits
- Sample Q&A file (5-10 queries with assistant answers + links)
- Disclaimer snippet used in UI (facts-only, no advice)

## 15. Risks and Mitigations
| Risk | Impact | Likelihood | Mitigation |
|---|---|---|---|
| Page structure/content changes on Groww | Med | Med | Store raw snapshots, include fetch timestamps, make selectors/parsing resilient |
| Incorrect URL/text in problem statement (typos/duplicates) | Med | High | Validate URLs during ingestion; maintain canonical URL list in config and document corrections |
| LLM hallucinates beyond retrieved context | High | Med | Strict prompt grounding, low temperature, answer-from-context rule, citation validation |
| Advice-seeking queries bypass refusal rules | High | Med | Rule-based intent checks + prompt guardrails; test refusal cases |
| Missing fact on approved pages | Med | Med | Respond with "not found in approved sources" and cite closest relevant approved page |

## 16. Milestones (Suggested)
- **M1:** Config + URL validation + data loading artifacts
- **M2:** Chunking + embedding + ChromaDB indexing
- **M3:** Retrieval + LLM response + citation/refusal guardrails
- **M4:** Tiny UI + sample Q&A + README/demo packaging

## 17. Open Questions
- Which exact Groq model name should be used in `.env` (the prompt text includes a likely typo: `qwen/qwen3.8-27b`)?
- Should "Last updated from sources" show fetch date or index build date?
- For statement-download questions not explicitly covered by the 5 pages, which approved page should be cited as the fallback?
- Should the assistant support only the 4 schemes + AMC page facts, or also general MF definitions when sourced from these pages?
- What is the expected hosting format for the prototype (local app, notebook, or deployed demo)? 

## 18. Acceptance Checklist
- [ ] Uses only the 5 approved URLs for scraping/indexing
- [ ] Every answer includes exactly one citation link
- [ ] No advice/performance claims/PII handling
- [ ] Answers <= 3 sentences with "Last updated from sources: ..."
- [ ] RAG stages implemented phase-wise with stored artifacts
- [ ] Config-driven chunking/embedding/vector DB/LLM settings
- [ ] README, source list, sample Q&A, and disclaimer snippet prepared
