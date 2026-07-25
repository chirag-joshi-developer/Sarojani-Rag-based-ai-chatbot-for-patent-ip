# Sarojani — hobby production deploy

**Public URL:** [https://sarojani.chiragjoshi.online](https://sarojani.chiragjoshi.online)

This guide is for a **single VPS** that already runs **Traefik** on ports 80/443 and a shared Docker network named `web`. Local development stays in [SETUP_GUIDE.md](./SETUP_GUIDE.md). Use **`docker-compose-production.yml`** on the server (not the dev `docker-compose.yml` with published DB ports).

---

## Part 1 — Before you leave your machine

### DNS and server access

- [ ] **DNS:** `A` record for `sarojani.chiragjoshi.online` → VPS public IP (propagation can take minutes to hours).
- [ ] **SSH** to the VPS works; Docker and Compose are installed.
- [ ] Confirm **`web` network** exists: `docker network inspect web` (infra maintainer creates it once).
- [ ] Traefik is running and **not** conflicting with your stack (you do **not** bind 80/443 on Sarojani).

### Secrets and `.env`

- [ ] Copy [`.env.production.example`](../.env.production.example) to `.env` **on the VPS only** (never commit).
- [ ] Set a **strong** `POSTGRES_PASSWORD` (not the dev default from local compose).
- [ ] Set **`OPENAI_API_KEY`** (billing enabled; production queries are metered).
- [ ] Set **`APP_ENV=production`** (Compose also forces this on the app service).
- [ ] Optional: LangSmith with a **prod** project name (e.g. `sarojani-ip-law-rag-prod`).
- [ ] Rotate any key that ever lived in git, screenshots, or chat.

### Data you will move (avoid re-embedding)

- [ ] **`corpus.dump`** — Postgres snapshot of ingested **documents + chunks** (embeddings included). Refresh before deploy if local DB changed:

  ```powershell
  # From D:\Sarojani while local postgres container is running
  docker exec sarojani-postgres pg_dump -U sarojani -d ip_law_rag -Fc `
    --data-only -t documents -t chunks -f /tmp/corpus.dump
  docker cp sarojani-postgres:/tmp/corpus.dump .\corpus.dump
  ```

  If your existing `corpus.dump` was a **full** dump (schema + data), see [Restore variants](#restore-variants) below instead of the default path.

- [ ] **`data/domain_centroid.json`** — required for the domain gate (already in repo / `data/` volume; re-copy from local if you recomputed it after ingestion).

- [ ] **Optional:** `data/raw_pdfs/` only if you plan to run ingestion on the server later (not needed if you restore `corpus.dump`).

### App and QA

- [ ] Local QA passed: `/health`, chat UI, sample `POST /query`, citations look correct.
- [ ] Optional: `python scripts/run_evals.py` green on local.
- [ ] Read VPS Traefik rules: unique router name **`sarojani`** (already set in `docker-compose-production.yml`).

### What you deliberately are *not* doing (hobby scope)

- No separate staging cluster, no K8s, no managed RDS.
- Postgres and Redis stay **private** (no host port maps) — good enough for a hobby app if the VPS firewall is sane.
- Swagger (`/docs`) stays enabled for your own debugging; rate limits apply to `/query` and analyze routes. Lock down later if the site gets unwanted traffic.

---

## Part 2 — Deploy on the VPS

### 1. Clone or update the repo

```bash
cd ~
git clone <your-repo-url> sarojani   # or cd existing && git pull
cd sarojani
```

### 2. Create `.env`

```bash
cp .env.production.example .env
nano .env   # passwords + OPENAI_API_KEY
```

### 3. Corpus files (usually skip)

If you deployed with **`git clone` / `git pull`**, you already have **`corpus.dump`** and **`data/domain_centroid.json`** in the repo. **You do not need `scp` for a first deploy** — go to step 4, then restore from `./corpus.dump` on the server (step 6).

**Use `scp` only when** your **local** dump or centroid is **newer** than what is on the VPS (e.g. you re-ingested locally and have not pushed yet, or you refreshed `corpus.dump` after the last deploy):

```powershell
scp .\corpus.dump user@YOUR_VPS_IP:~/sarojani/corpus.dump
scp .\data\domain_centroid.json user@YOUR_VPS_IP:~/sarojani/data/domain_centroid.json
```

Replace `user@YOUR_VPS_IP` with your SSH login.

### 4. Build and start the stack

```bash
cd ~/sarojani
docker compose -f docker-compose-production.yml build
docker compose -f docker-compose-production.yml up -d
docker compose -f docker-compose-production.yml ps
```

Wait until **postgres**, **redis**, and **app** are up; postgres should be **healthy** before the app starts.

### 5. Run migrations (empty DB schema)

If the **app container is healthy**:

```bash
docker compose -f docker-compose-production.yml exec app alembic upgrade head
```

If you see **“Container is restarting”**, the app is crash-looping — run migrations in a **one-off** container (same image, no uvicorn):

```bash
docker compose -f docker-compose-production.yml run --rm app alembic upgrade head
```

Check why the app restarts: `docker compose -f docker-compose-production.yml logs app --tail 100` (common: missing code in the image — rebuild after `git pull` — or **OOM** loading the local reranker on a small VPS).

### 6. Restore corpus (skip re-embedding)

Copy dump into the postgres container and restore **data only** (matches the recommended export above):

```bash
docker cp ~/sarojani/corpus.dump sarojani-postgres:/tmp/corpus.dump

docker compose -f docker-compose-production.yml exec postgres \
  pg_restore -U sarojani -d ip_law_rag \
  --data-only --disable-triggers --no-owner --no-privileges \
  /tmp/corpus.dump
```

Harmless warnings about existing rows or constraints are common on re-run; errors about **missing tables** mean migrations did not run.

**Validate row counts** (rough check):

```bash
docker compose -f docker-compose-production.yml exec postgres \
  psql -U sarojani -d ip_law_rag -c "SELECT COUNT(*) FROM documents; SELECT COUNT(*) FROM chunks;"
```

Compare to local (`validate_ingestion.py` or the same SQL locally).

#### Restore variants

| Your dump type | Order |
|----------------|--------|
| **Data-only** (`-t documents -t chunks`, recommended) | Migrations → `pg_restore --data-only` |
| **Full custom dump** (schema included) | Restore into empty DB with `pg_restore --clean --if-exists` **or** recreate volume and restore before app traffic; then confirm `alembic_version` matches `head` |

If restore fails, fix locally and re-export; do not run full ingestion on the VPS unless you accept OpenAI cost and time.

### 7. Smoke test

```bash
curl -sS https://sarojani.chiragjoshi.online/health | jq .
curl -sS https://sarojani.chiragjoshi.online/ready
```

In a browser:

1. [https://sarojani.chiragjoshi.online/](https://sarojani.chiragjoshi.online/) — chat UI  
2. Ask a known-good IP law question; check citations and disclaimer  
3. First HTTPS request may take a few seconds while Let’s Encrypt issues a cert  

If **502**: `docker compose -f docker-compose-production.yml logs -f app` (crash, OOM during reranker warmup, or wrong Traefik port).

---

## Part 3 — After production is live

### Immediate (same day)

- [ ] Confirm `/health` shows `"environment": "production"` and postgres/redis **ok**.
- [ ] Run one **off-domain** query (“weather today”) — should be gated politely.
- [ ] Note OpenAI usage dashboard after a few real queries (cost guardrail).
- [ ] Optional: enable LangSmith tracing for the first week, then turn off if noise is high.

### Backups (lightweight)

- [ ] **Postgres volume:** periodic dump from the server (weekly is enough for hobby):

  ```bash
  docker compose -f docker-compose-production.yml exec -T postgres \
    pg_dump -U sarojani -d ip_law_rag -Fc --data-only -t documents -t chunks \
    > ~/backups/sarojani-corpus-$(date +%F).dump
  ```

- [ ] Store dumps **off the VPS** (your PC or cloud storage); they contain your corpus text, not API keys.
- [ ] Keep a fresh **`corpus.dump`** on your dev machine whenever you re-ingest locally.

### Updates (new app code)

```bash
cd ~/sarojani
git pull
docker compose -f docker-compose-production.yml build app
docker compose -f docker-compose-production.yml up -d
docker compose -f docker-compose-production.yml exec app alembic upgrade head
```

DB volume persists across app rebuilds; re-run restore only if you intentionally reset Postgres.

### Ingestion on the server (only if needed)

If you add PDFs later **on the VPS**:

1. Copy PDFs into `data/raw_pdfs/`
2. Run ingestion **inside** the app container (needs Tesseract in image — not in slim Dockerfile today) **or** ingest locally and re-export `corpus.dump` + restore.

Default hobby path: **ingest locally → dump → restore on VPS**.

### Security hygiene (minimal but real)

- [ ] `.env` only on server, file mode `600` if you can (`chmod 600 .env`).
- [ ] No published **5432/6379** on the host (production compose already avoids this).
- [ ] Rotate `POSTGRES_PASSWORD` and `OPENAI_API_KEY` if leaked.
- [ ] Watch disk on the VPS (Postgres volume + Docker images; local reranker model cache uses RAM/disk on first query).

### Troubleshooting

| Symptom | Check |
|---------|--------|
| **`exec`: container is restarting** | `logs app --tail 100`; run `docker compose … run --rm app alembic upgrade head` for migrations; rebuild app after pull |
| 404 from Traefik | App on `web` network? `traefik.enable=true`? Hostname typo? |
| 502 Bad Gateway | App logs; reranker OOM; postgres not ready |
| Queries fail / no citations | Restore row counts; `domain_centroid.json` under `/app/data` |
| Everyone hits rate limit at once | App uses `X-Forwarded-For` in production behind Traefik |
| `degraded` health | `.env` DB password matches compose; redis/postgres containers healthy |

---

## Quick command reference

```bash
# Logs
docker compose -f docker-compose-production.yml logs -f app

# Restart app only
docker compose -f docker-compose-production.yml restart app

# Shell in app container
docker compose -f docker-compose-production.yml exec app bash
```

For Traefik and the shared `web` network, see the infra hosting guide in your VPS repo (router names must stay unique across all apps).
