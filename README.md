# Document Similarity / Plagiarism Detection

Small service that flags academic text overlap / AI-generated prose by combining semantic vector search, sentence-level heuristics, and machine-detection models.

## Highlights

- **Async-first design**: Go API accepts submissions, marks them as `processing`, and pushes IDs into a Redis queue so the heavy NLP work is offloaded immediately.
- **Semantic + lexical matching**: worker builds sentence-transformers embeddings (384d) for cosine similarity, and also compares sentences with a Jaccard index to catch surface-level overlaps.
- **AI detection signal**: every document is scored by `followsci/bert-ai-text-detector`, so the frontend can show an “AI-generated?” badge with confidence.
- **Demo-ready UI**: simple page with text area, check button, and mock response for quick demos.

## Architecture Overview

| Component | Tech Stack | Responsibility |
|-----------|------------|----------------|
| Core API | Go 1.23, Gin, pgx, go-redis | REST endpoints, PostgreSQL CRUD, Redis enqueue, legacy `/api/check` and `/api/mock` for frontends |
| Worker | Python 3.11, Celery, sentence-transformers, transformers, pgvector, psycopg | Sentence embedding, pgvector query, sentence Jaccard, AI detection, updates records |
| Database | PostgreSQL 17 + `pgvector` | Documents, corpus, vector embeddings, similarity results, AI flags |
| Broker | Redis | Redis `doc:queue` between Go API and Python listener → Celery |
| Listener | Python script | BLPOP on Redis, dispatch Celery task |
| Frontend | Plain HTML/CSS/JS | Status polling, renders matches and AI badge, offers demo stub |

## End-to-End Flow

1. Client `POST /api/v1/documents` with text → API stores row (`status=processing`), pushes ID into Redis, returns `202 Accepted`.
2. Listener script (`listener.py`) BLPOPs Redis `doc:queue` and calls `process_document.delay(id)` on the Celery worker.
3. Celery task:
   - Loads document text, embeds with `sentence-transformers/all-MiniLM-L6-v2` (384 dims).
   - Calls `pgvector` cosine similarity query; obtains top candidates.
   - Runs sentence-level Jaccard between query sentences and corpus sentences.
   - Runs `followsci/bert-ai-text-detector` to mark AI prose with confidence.
   - Merges cosine + Jaccard scores and updates document row (`similarity`, `matches`, `ai_generated_suspected`, `ai_confidence`, `status=completed`).
4. Client polls `GET /api/v1/documents/{id}` until `status` flips to `completed`, then renders similarity percentage, matched snippets, AI badge/confidence on the frontend.

## Deployment & Running

### Recommended (Docker Compose)

```bash
docker compose up --build
```

- API exposed on `http://localhost:8080`
- Worker cleans queue, listener drives Celery tasks, PostgreSQL + Redis run inside containers.
- Models (sentence-transformers, torch, etc.) download during build; allow several minutes the first time.

### Local Development (without Docker)

1. Install PostgreSQL 17 with `pgvector` (or use Docker just for the DB) and Redis.
2. Run `init.sql` to create tables and vector columns.
3. Seed corpus embeddings: `cd worker && python seed_corpus.py`.
4. Run Go API: `cd api && go run .`.
5. Start Celery worker: `cd worker && celery -A celery_app worker -l info -Q celery`.
6. Start listener: `cd worker && python listener.py`.
7. Open the frontend via Python server or `uvicorn backend.main:app --reload` for the old FastAPI mock (if you need quick UI).

## Testing & Mocking

- `/api/mock` returns a canned response so the frontend shows badges even without corpus hits.
- `/api/check` (legacy FastAPI) still exists for quick checks without spinning up the full Go + Celery stack.
- Unit tests can wrap `worker.tasks.process_document` by mocking `psycopg` and `sentence-transformers`.

## Troubleshooting

- **Docker “pipe not found”**: ensure Docker Desktop is running (watch for “Docker is running” in the tray). Restart if the Windows pipe (`dockerDesktopLinuxEngine`) is missing.
- **Slow builds**: sentence-transformers and torch are heavy; run `docker compose up` without `--build` once the images exist.
- **AI badge missing**: check `ai_generated_suspected` and `ai_confidence` columns in the `documents` table; they depend on the Hugging Face model downloading successfully during the Celery task.

## Future Enhancements

- Replace sentence-transformers with GPU-backed embedding or call a managed embedding API (OpenAI, Hugging Face Inference).
- Add server-sent events (SSE) or websockets so the frontend gets notified when `status=completed` instead of polling.
- Introduce PostgreSQL materialized views or PGNotify for real-time updates and analytics (which papers appear most often).
- Harden AI detection with LLM-DetectAIve or ensemble models for more nuanced human/machine labeling.
