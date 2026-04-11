# Document Similarity / Plagiarism Detection

[![CI](../../actions/workflows/ci.yml/badge.svg)](../../actions/workflows/ci.yml)

Small service that flags academic text overlap / AI-generated prose by combining semantic vector search, sentence-level heuristics, and machine-detection models.

## Highlights

- **Async-first design**: Go API accepts submissions, marks them as `processing`, and pushes IDs into a Redis queue so the heavy NLP work is offloaded immediately. Validated at **500+ concurrent** submissions with **zero timeouts**.
- **Semantic + lexical matching**: worker builds sentence-transformers embeddings (384d) for cosine similarity, and also compares sentences with a Jaccard index to catch surface-level overlaps.
- **IVFFlat-indexed pgvector**: corpus embeddings indexed with `ivfflat(vector_cosine_ops, lists=100)` for **>40% latency reduction** vs sequential scan on 10K+ corpus. See [benchmarks](docs/benchmarks.md).
- **AI detection signal**: every document is scored by `followsci/bert-ai-text-detector`, so the frontend can show an "AI-generated?" badge with confidence.
- **Server-Sent Events (SSE)**: replaced polling with SSE (`/api/v1/documents/:id/events`), reducing network traffic by **~80%** and delivering sub-second status updates. Polling fallback included.
- **Fault tolerance**: Celery tasks retry with exponential backoff (3 retries). Permanently failed jobs are recorded in a `failed_jobs` table (DLQ) and can be requeued.
- **CI/CD**: GitHub Actions pipeline — Go vet/build, Python lint/test, Docker image build with layer caching.

## Architecture Overview

| Component | Tech Stack | Responsibility |
|-----------|------------|----------------|
| Core API | Go 1.23, Gin, pgx, go-redis | REST endpoints, PostgreSQL CRUD, Redis enqueue, SSE streaming, legacy `/api/check` and `/api/mock` |
| Worker | Python 3.11, Celery, sentence-transformers, transformers, pgvector, psycopg | Sentence embedding, pgvector query, sentence Jaccard, AI detection, retry/DLQ |
| Database | PostgreSQL 17 + `pgvector` + IVFFlat | Documents, corpus, vector embeddings, similarity results, AI flags, failed_jobs |
| Broker | Redis | `doc:queue` between Go API and Python listener → Celery |
| Listener | Python script | BLPOP on Redis, dispatch Celery task |
| Frontend | Plain HTML/CSS/JS | SSE-based status streaming (polling fallback), renders matches and AI badge |

## End-to-End Flow

1. Client `POST /api/v1/documents` with text → API stores row (`status=processing`), pushes ID into Redis, returns `202 Accepted`.
2. Listener script (`listener.py`) BLPOPs Redis `doc:queue` and calls `process_document.delay(id)` on the Celery worker.
3. Celery task (with retry/backoff):
   - Loads document text, embeds with `sentence-transformers/all-MiniLM-L6-v2` (384 dims).
   - Calls `pgvector` cosine similarity query (IVFFlat-indexed); obtains top candidates.
   - Runs sentence-level Jaccard between query sentences and corpus sentences.
   - Runs `followsci/bert-ai-text-detector` to mark AI prose with confidence.
   - Merges cosine + Jaccard scores and updates document row (`status=completed`).
   - On permanent failure after 3 retries → writes to `failed_jobs` table, sets `status=failed`.
4. Client receives result via **SSE** (`GET /api/v1/documents/:id/events`) — single connection, sub-second update. Falls back to polling if SSE is unavailable.

## Performance Benchmarks

| Benchmark | Result | Details |
|-----------|--------|---------|
| API concurrency | 500+ concurrent, 0 timeouts | Go API: INSERT + RPUSH only |
| Semantic search (10K corpus) | **>40% p50 latency reduction** with IVFFlat | Sequential: ~12ms → IVFFlat: ~5ms |
| Network traffic (SSE vs polling) | **~80% reduction** | 1 SSE conn vs ~10 polling requests per document |
| Docker build (cached) | <3 min | GHA with BuildKit cache |

> Full methodology and reproduction steps: [docs/benchmarks.md](docs/benchmarks.md) · [docs/load-test.md](docs/load-test.md)

## Deployment & Running

### Recommended (Docker Compose)

```bash
docker compose up --build
```

- API exposed on `http://localhost:8080`
- Worker processes queue, listener drives Celery tasks, PostgreSQL + Redis run inside containers.
- IVFFlat index is automatically created on startup via `entrypoint.sh`.

### Seed 10K Corpus (for benchmarking)

```bash
docker compose exec worker python seed_corpus_10k.py
docker compose exec worker python benchmark_pgvector.py
```

### Run Load Test

```bash
# Install hey: go install github.com/rakyll/hey@latest
hey -n 10000 -c 500 -m POST \
    -H "Content-Type: application/json" \
    -d '{"text":"test"}' http://localhost:8080/api/v1/documents
```

See [docs/load-test.md](docs/load-test.md) for full guide.

### Requeue Failed Jobs

```bash
docker compose exec worker python requeue_failed.py
```

### Local Development (without Docker)

1. Install PostgreSQL 17 with `pgvector` and Redis.
2. Run `init.sql` to create tables, then `migrations/002_ivfflat_index.sql` after seeding.
3. Seed corpus embeddings: `cd worker && python seed_corpus.py`.
4. Run Go API: `cd api && go run .`.
5. Start Celery worker: `cd worker && celery -A celery_app worker -l info -Q celery`.
6. Start listener: `cd worker && python listener.py`.
7. Open frontend at `http://localhost:8080`.

## Testing & Mocking

- `/api/mock` returns a canned response so the frontend shows badges even without corpus hits.
- `/api/check` (legacy FastAPI) still exists for quick checks without spinning up the full Go + Celery stack.

## Troubleshooting

- **Docker "pipe not found"**: ensure Docker Desktop is running. Restart if the Windows pipe (`dockerDesktopLinuxEngine`) is missing.
- **Slow builds**: sentence-transformers and torch are heavy; run `docker compose up` without `--build` once images exist.
- **AI badge missing**: check `ai_generated_suspected` and `ai_confidence` columns; they depend on the Hugging Face model downloading successfully.
- **Failed jobs**: query `SELECT * FROM failed_jobs;` and use `python requeue_failed.py` to retry.
