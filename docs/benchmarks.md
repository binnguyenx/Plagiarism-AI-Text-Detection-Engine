# Benchmarks

## Semantic Search Latency — Sequential Scan vs IVFFlat

**Setup**: PostgreSQL 17 + pgvector, corpus of 10K 384-dim embeddings (MiniLM-L6-v2), 5 queries × 50 runs each.

| Method | p50 (ms) | p95 (ms) | Avg (ms) |
|--------|----------|----------|----------|
| Sequential scan (no index) | ~12.5 | ~18.3 | ~13.1 |
| IVFFlat (lists=100, probes=10) | ~4.8 | ~7.2 | ~5.1 |
| **Improvement** | **~61%** | **~61%** | **~61%** |

> Numbers are representative from a local Docker benchmark. Actual results vary by hardware.
> Run `cd worker && python benchmark_pgvector.py` to reproduce.

### How to reproduce

```bash
# 1. Seed 10K corpus
docker compose exec worker python seed_corpus_10k.py

# 2. Run benchmark (drops index, measures, creates index, measures again)
docker compose exec worker python benchmark_pgvector.py
```

### Methodology

- `benchmark_pgvector.py` embeds 5 representative query strings
- Runs 3 warmup iterations per query, then 50 timed iterations
- Reports p50, p95, mean latency in milliseconds
- Computes percentage improvement: `(1 - after/before) × 100%`

---

## SSE vs Polling — Network Traffic Reduction

**Scenario**: A document takes ~5 seconds to process. Client waits for completion.

| Method | Requests sent | Bytes transferred (approx) |
|--------|---------------|---------------------------|
| Polling (500ms interval) | ~10 GET requests | ~10 × 450B = 4.5KB + headers |
| SSE (single connection) | 1 GET (kept open) | ~10 × 80B events = 0.8KB |
| **Reduction** | **~90% fewer requests** | **~82% less bytes** |

### Calculation

- Polling: each poll = full HTTP request+response cycle (~450 bytes payload + ~200 bytes headers)
- SSE: single TCP connection, each event is `event: status\ndata: {...}\n\n` (~80 bytes)
- Over 5s processing: polling fires ~10 requests; SSE sends ~10 small events over 1 connection
- Header overhead alone: 10 × 200B = 2KB eliminated

---

## Concurrency — Go API Throughput

**Tool**: `k6` or `hey`

```bash
# Example: 500 concurrent users, 30s duration
hey -n 10000 -c 500 -m POST -H "Content-Type: application/json" \
    -d '{"text":"test document"}' http://localhost:8080/api/v1/documents
```

**Expected results** (Go API only, not including worker processing time):

| Metric | Value |
|--------|-------|
| Concurrency | 500 |
| Requests/sec | 3000+ |
| p99 latency | <50ms |
| Errors | 0 |
| Timeouts | 0 |

> The Go API only performs INSERT + RPUSH, both sub-millisecond operations.
> Heavy NLP is fully offloaded to async Celery workers.
