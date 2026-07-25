# Sarojani

Retrieval-augmented Q&A over **Indian IP and patent law** (Acts, Rules, policies, and judgments). Answers are grounded in a curated PDF corpus, include **verifiable citations**, and carry an explicit **not legal advice** disclaimer.

**Live demo:** [https://sarojani.chiragjoshi.online](https://sarojani.chiragjoshi.online)

---

## Run locally

You need **Python 3.11+**, **Docker**, and an **OpenAI API key** (for queries; restoring the bundled database snapshot skips re-embedding).

### 1. Clone and configure

```bash
git clone <repository-url>
cd Sarojani
python -m venv .venv
```

**Windows (PowerShell):** `.\.venv\Scripts\Activate.ps1`  
**macOS / Linux:** `source .venv/bin/activate`

```bash
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env`: set `POSTGRES_PASSWORD` and `DATABASE_URL` to match, and add `OPENAI_API_KEY`. Step-by-step key setup is in [docs/SETUP_GUIDE.md](docs/SETUP_GUIDE.md).

### 2. Start Postgres and Redis

```bash
docker compose up -d postgres redis
docker compose ps   # wait until both are healthy
```

### 3. Database schema and corpus

Apply migrations:

```bash
alembic upgrade head
```

**Fast path (recommended):** the repo includes `corpus.dump` — a Postgres data snapshot with documents, chunks, and embeddings. Restore it so you do not re-run ingestion or pay for embeddings:

```bash
docker cp corpus.dump sarojani-postgres:/tmp/corpus.dump
docker exec sarojani-postgres pg_restore -U sarojani -d ip_law_rag \
  --data-only --disable-triggers --no-owner --no-privileges /tmp/corpus.dump
```

Check row counts:

```bash
docker exec sarojani-postgres psql -U sarojani -d ip_law_rag \
  -c "SELECT COUNT(*) AS documents FROM documents; SELECT COUNT(*) AS chunks FROM chunks;"
```

`data/domain_centroid.json` is already in the tree (used for the out-of-domain gate). If you change the corpus, recompute it:

```bash
python scripts/compute_domain_centroid.py
```

**Full re-ingest (optional):** put PDFs in `data/raw_pdfs/` and run `python scripts/run_ingestion.py` (requires Tesseract for scanned pages). See [docs/SETUP_GUIDE.md](docs/SETUP_GUIDE.md).

### 4. Run the API

```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

Or the full stack in Docker:

```bash
docker compose up -d --build
```

### 5. Try it

| What | URL |
|------|-----|
| Chat UI | [http://localhost:8000/](http://localhost:8000/) |
| OpenAPI | [http://localhost:8000/docs](http://localhost:8000/docs) |
| Health | [http://localhost:8000/health](http://localhost:8000/health) |

Example:

```bash
python scripts/test_retrieval.py "What does Section 3(k) exclude from patentability?"
pytest
```

Optional regression set: `python scripts/run_evals.py`

### Deploy to production

Hobby VPS deploy behind Traefik: [docs/PRODUCTION.md](docs/PRODUCTION.md) and `docker-compose-production.yml`.

---

## What makes this more than “embeddings + chat”

These pieces are deliberate choices for a **legal-domain** RAG system: citation integrity, noisy PDFs, section-style queries, and a public-facing API.

### Ingestion

| Feature | Why it is here |
|--------|----------------|
| **Structural splitting** | Indian materials follow sections, orders, and headings; splitting on structure keeps chunks legally meaningful instead of arbitrary token windows. |
| **Semantic chunking** | Within each section, breakpoints use embedding similarity so clauses are not cut mid-thought. |
| **Contextual chunk prefixes** | A short LLM-generated sentence situates each chunk in its document (court, section, issue) before embedding — improves retrieval when chunks look similar out of context. |
| **Content-hash UPSERT** | Re-running ingestion is idempotent: unchanged text does not duplicate rows or re-embed. |
| **OCR + quarantine** | Scanned PDF pages go through Tesseract; low-quality OCR is quarantined rather than embedded as garbage. |
| **Metadata extraction** | Title, type (act / rule / judgment), court, and dates support filtering and display in citations. |

### Retrieval

| Feature | Why it is here |
|--------|----------------|
| **Hybrid search (vector + BM25)** | Statute questions often match exact section numbers lexically; conceptual questions need semantics. Both channels are combined with **reciprocal rank fusion (RRF)**. |
| **pgvector HNSW + full-text** | Vectors live in Postgres next to relational metadata; no separate vector DB to operate for this scale. |
| **Cross-encoder reranking** | A local BGE reranker (or optional Cohere API) re-scores the fused list so the LLM sees the best few passages. |
| **Neighbor expansion** | Adjacent chunks from the same document are pulled in when scores suggest the answer spans multiple paragraphs. |
| **Query expansion (IP vocabulary)** | Lightweight heuristics expand common IP terms so retrieval queries align with how the corpus is written. |
| **Domain gate** | Query embedding vs corpus centroid blocks obvious off-topic questions before any expensive retrieval/generation. |
| **Route decomposition** | A cheap model can bias retrieval toward acts vs judgments when the question type is clear. |

### Generation and agent flow

| Feature | Why it is here |
|--------|----------------|
| **Two-tier LLM usage** | `gpt-4o-mini` for decomposition and annotation; `gpt-4o` for final synthesis — cost control without skipping quality on the user-facing answer. |
| **Structured synthesis + citations** | The model returns citations tied to `chunk_id`; **citation verification** rejects answers that cite chunks that were not retrieved (with one retry). |
| **Confidence and fallbacks** | Low-confidence or failed verification returns a safe message (and sometimes top retrieved snippets) instead of a confident hallucination. |
| **FAQ short-circuit** | Common definitional IP terms get a small curated answer without a full RAG call. |
| **Document upload analysis** | Users can upload a short PDF/DOCX; the app extracts text and runs the same retrieval stack to compare against corpus judgments and provisions. |
| **LangGraph / traced pipeline** | The query path is implemented as an explicit staged runner (sanitize → gate → retrieve → synthesize → verify), with optional LangSmith tracing for debugging. |

### Caching and performance

| Feature | Why it is here |
|--------|----------------|
| **Redis embedding cache** | Identical query strings skip repeat OpenAI embedding calls. |
| **Semantic response cache** | Near-duplicate questions (high embedding similarity) reuse prior answers within a TTL. |
| **Annotation cache** | Contextual prefixes are cached by content hash during ingestion. |

### Security and operations

| Feature | Why it is here |
|--------|----------------|
| **Input sanitization, injection checks, PII redaction** | Public `/query` needs basic guardrails before text hits the LLM or logs. |
| **Output filtering** | Blocks obvious unsafe patterns in responses. |
| **Rate limiting** | Redis sliding window per client IP (respects `X-Forwarded-For` in production behind a reverse proxy). |
| **Metrics endpoint** | `/metrics` exposes counters for queries, cache hits, domain refusals, and citation failures — useful when tuning retrieval. |
| **Eval script** | `scripts/run_evals.py` runs a fixed question set against the live pipeline for regression checks. |

---

## Tech stack

FastAPI · PostgreSQL + pgvector · Redis · SQLAlchemy (async) · Alembic · OpenAI embeddings & chat · sentence-transformers (reranker) · LangSmith (optional) · Docker Compose

---

## Repository layout

| Path | Role |
|------|------|
| `api/` | Routes, middleware (rate limit, request ID), chat UI |
| `agent/` | End-to-end query orchestration |
| `ingestion/` | PDF load, OCR, chunk, embed, store |
| `retrieval/` | Hybrid search, fusion, rerank, domain gate |
| `generation/` | Decompose, synthesize, citations, document analyzer |
| `security/` | Sanitizer, injection, PII, output filter |
| `caching/` | Redis clients, embedding and semantic caches |
| `observability/` | Logging, metrics, LangSmith setup |
| `db/` | Models and async session |
| `scripts/` | Ingestion, evals, validation, centroid |
| `docs/` | Setup, production, and troubleshooting |

---

## Disclaimer

This project is for **research and engineering demonstration**. It does **not** provide legal advice. Generated answers include a disclaimer where applicable.
