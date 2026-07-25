# Sarojani — Step-by-step setup guide

Follow these steps in order. You only need **OpenAI** before ingestion/query work; **LangSmith** is optional but recommended when you start using LLMs.

---

## What you are setting up (this repo phase)

| Component | Purpose |
|-----------|---------|
| **Docker Compose** | Postgres + pgvector, Redis, FastAPI app |
| **Alembic** | Database tables for documents, chunks, evals |
| **`.env`** | API keys and connection strings |

Not built yet in this phase: PDF ingestion, `/query`, reranker models, eval runs. Those come in later build phases.

---

## Step 0 — Prerequisites on your machine

1. **Python 3.11+** — check: `python --version`
2. **Docker Desktop** — running (Windows: WSL2 backend recommended)
3. **Git** (optional) — to clone/version the project

---

## Step 1 — Project folder and virtual environment

```powershell
cd D:\Sarojani
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

If PowerShell blocks activation: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, then retry.

---

## Step 2 — Create your `.env` file

```powershell
copy .env.example .env
```

Open `.env` in an editor. You will fill keys in Steps 3–4.

**Minimum for infra only (health check):**

- Set `POSTGRES_PASSWORD` to something you remember (must match what Docker uses).
- Leave `OPENAI_API_KEY` empty until Step 3 if you are only testing `/health`.

**`DATABASE_URL`** — for local dev with Docker Postgres on your machine, keep:

```env
POSTGRES_HOST=localhost
DATABASE_URL=postgresql+asyncpg://sarojani:YOUR_PASSWORD@localhost:5432/ip_law_rag
```

Replace `YOUR_PASSWORD` with the same value as `POSTGRES_PASSWORD`.

---

## Step 3 — OpenAI API key (required before ingestion & Q&A)

1. Go to [https://platform.openai.com](https://platform.openai.com) and sign in or create an account.
2. Open **API keys**: [https://platform.openai.com/api-keys](https://platform.openai.com/api-keys)
3. Click **Create new secret key**, copy the key (you will not see it again).
4. In `.env`, set:

```env
OPENAI_API_KEY=sk-proj-...
```

5. Ensure billing/credits are enabled on the OpenAI account (embeddings and chat calls are metered).

**Used later for:** embeddings (`text-embedding-3-small`), cheap steps (`gpt-4o-mini`), final answers (`gpt-4o`).

You can start Docker and run migrations **without** this key; `/health` does not call OpenAI.

---

## Step 4 — LangSmith (optional — tracing & debugging)

LangSmith shows each LLM/retrieval step when you build Phases 5–10. Safe to skip until you run ingestion or queries.

1. Go to [https://smith.langchain.com](https://smith.langchain.com) and sign up (Google/GitHub/email).
2. Open **Settings → API Keys** (or [https://smith.langchain.com/settings](https://smith.langchain.com/settings)).
3. Create an API key and copy it.
4. In `.env`:

```env
LANGCHAIN_TRACING_V2=true
LANGCHAIN_API_KEY=lsv2_pt_...
LANGCHAIN_PROJECT=sarojani-ip-law-rag
```

5. After the app starts, runs appear under that project name in the LangSmith UI.

   - Open [https://smith.langchain.com](https://smith.langchain.com) → **Projects** → **`sarojani-ip-law-rag`** (created on first traced run).
   - **GitHub is not required** — local `uvicorn` sends traces with `LANGCHAIN_API_KEY` only.
   - Verify connectivity:

     ```powershell
     python scripts/check_langsmith.py
     ```

     If that prints `API key OK`, open the project link it prints and refresh **Runs**.
   - Use **Tracing** / **Runs** (not Datasets or Evaluators unless you configure those separately).
   - **Restart `uvicorn` after changing tracing env vars** so the OpenAI client is wrapped and env is applied at startup.
   - Traces appear on **POST /query** and on OpenAI calls (embeddings + chat) when `LANGCHAIN_TRACING_V2=true` and `LANGCHAIN_API_KEY` is set.
   - **EU workspace?** In LangSmith → **Settings → API Keys**, copy the API URL and set `LANGSMITH_ENDPOINT=` to that value in `.env`, then re-run `check_langsmith.py --endpoint <url>`.

To disable tracing: set `LANGCHAIN_TRACING_V2=false`.

---

## Step 5 — Start Postgres and Redis (Docker)

From `D:\Sarojani` with Docker running:

```powershell
docker compose up -d postgres redis
```

Wait until healthy:

```powershell
docker compose ps
```

Both `postgres` and `redis` should show **healthy**.

---

## Step 6 — Run database migrations

With venv active and `.env` pointing at `localhost:5432`:

```powershell
alembic upgrade head
```

Expected: migration `001_initial` creates `documents`, `chunks`, `eval_runs`, `eval_results`, pgvector extension, HNSW and full-text indexes.

**If connection fails:** confirm `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` match `docker-compose.yml` and that port 5432 is not used by another Postgres.

---

## Step 7 — Run the API

**Option A — Local Python (good for development)**

```powershell
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

**Option B — Full stack in Docker**

```powershell
docker compose up -d --build
```

---

## Step 8 — Verify infrastructure

1. **Swagger UI:** [http://localhost:8000/docs](http://localhost:8000/docs)
2. **Liveness:** [http://localhost:8000/ready](http://localhost:8000/ready) → `{"status":"alive"}`
3. **Health (Postgres + Redis + pgvector):** [http://localhost:8000/health](http://localhost:8000/health)

Healthy example:

```json
{
  "status": "ok",
  "app": "sarojani",
  "environment": "development",
  "postgres": "ok",
  "redis": "ok"
}
```

If `status` is `degraded`, read the `postgres` / `redis` messages — usually wrong `.env` host or services not up.

**Optional script:**

```powershell
python scripts/verify_setup.py
```

---

## Step 9 — Ingest the corpus (Phase 3 — now available)

Prerequisites: `OPENAI_API_KEY` set in `.env`, Postgres + Redis up, migrations applied.

1. Copy your corpus PDFs into `data/raw_pdfs/`.
2. (Optional, for scanned PDFs) Install Tesseract OCR:
   - Windows: install the UB-Mannheim build and ensure `tesseract.exe` is on `PATH`.
   - Without Tesseract, scanned pages are safely **quarantined** (flagged, never embedded) instead of producing garbage.
3. Test on a few files first:

   ```powershell
   python scripts/run_ingestion.py --limit 3
   ```

4. Run the full corpus:

   ```powershell
   python scripts/run_ingestion.py
   ```

At the end you get a summary: documents processed, chunks written, OCR pages recovered, pages quarantined, token usage, and any documents needing manual metadata backfill. Re-running is idempotent — no duplicate chunks (UPSERT on content hash).

Useful flags: `--dir <path>` (override PDF folder), `--file <name.pdf>` (single file), `--limit N`.

Validate checkpoint:

```powershell
python scripts/validate_ingestion.py
```

**Backup:** `corpus.dump` (documents + chunks data) is a portable snapshot; restore with `pg_restore` into a fresh DB after migrations. A copy is included in the repo for quick local setup.

---

## Step 10 — Retrieval (Phase 4)

After ingestion validates:

```powershell
python scripts/compute_domain_centroid.py
python scripts/test_retrieval.py "What does Section 3(k) exclude from patentability?"
```

Off-domain smoke test:

```powershell
python scripts/test_retrieval.py "what is the weather today?"
```

---

## Step 11 — Ask questions (Phases 5–10)

Prerequisites: corpus ingested, `data/domain_centroid.json` computed, Redis + Postgres up, `OPENAI_API_KEY` set.

```powershell
uvicorn main:app --reload --port 8000
```

1. Chat UI: [http://localhost:8000/](http://localhost:8000/) (or `/chat`)
2. Swagger: [http://localhost:8000/docs](http://localhost:8000/docs) → **POST /query**
3. Metrics: [http://localhost:8000/metrics](http://localhost:8000/metrics)
4. Optional eval regression:

   ```powershell
   python scripts/run_evals.py
   ```

Every answer includes citations (verified against retrieved chunks), a confidence level, and a **not legal advice** disclaimer appended by code.

---

## Step 10 — What to do next (build roadmap)

| Order | Phase | You will need |
|-------|--------|----------------|
| 1 | **Ingestion** (done for 39/54 PDFs — re-run when online for rest) | OpenAI key, PDFs in `data/raw_pdfs/` |
| 2 | **Retrieval** (Phase 4 — code ready) | Migrated DB with embedded chunks |
| 3 | **Query API** | OpenAI + optional LangSmith |
| 4 | **Security / rate limits** | Redis (already running) |

Use the BRD build order: do not wire the full agent until retrieval and generation modules exist.

---

## Troubleshooting

| Problem | Fix |
|---------|-----|
| Port 5432 in use | Stop local Postgres or change `POSTGRES_PORT` in `.env` and `docker-compose.yml` ports |
| `pgvector extension not installed` | Use image `pgvector/pgvector:pg16` (already in compose); recreate volume if an old DB existed |
| Redis connection refused | `docker compose up -d redis` |
| App in Docker cannot reach DB | App service uses `POSTGRES_HOST=postgres`; your **local** alembic uses `localhost` |
| OpenAI 401 | Invalid or missing `OPENAI_API_KEY` |

---

## Security reminders

- Never commit `.env` (it is in `.gitignore`).
- Rotate keys if they leak.
- This system is **not legal advice**; a disclaimer will be appended automatically in the query phase.

---

## Quick reference — `.env` checklist

- [ ] `POSTGRES_PASSWORD` changed from default
- [ ] `DATABASE_URL` matches user/password/host/db
- [ ] `OPENAI_API_KEY` set (before LLM work)
- [ ] `LANGCHAIN_TRACING_V2` + `LANGCHAIN_API_KEY` (optional)
- [ ] `RAW_PDF_DIR=./data/raw_pdfs` (for later ingestion)

When all infra steps pass, you are ready for the **ingestion pipeline** build phase.

---

## Production (hobby VPS)

When local QA is done and you have a `corpus.dump` to avoid re-embedding, use **[PRODUCTION.md](./PRODUCTION.md)** with `docker-compose-production.yml` on the server (`sarojani.chiragjoshi.online`).
