# Load Testing Guide

## Prerequisites

Install one of:
- [hey](https://github.com/rakyll/hey): `go install github.com/rakyll/hey@latest`
- [k6](https://k6.io/): `brew install k6` / `choco install k6`

## Start the stack

```bash
docker compose up --build -d
```

## Test 1: API Throughput (POST /api/v1/documents)

Validates the claim: **500+ concurrent requests with zero timeouts**.

```bash
# 500 concurrent, 10000 total requests
hey -n 10000 -c 500 -m POST \
    -H "Content-Type: application/json" \
    -d '{"text":"Machine learning is a subset of artificial intelligence that enables systems to learn."}' \
    http://localhost:8080/api/v1/documents
```

**What to look for:**
- `Status code distribution`: 100% should be `202`
- `Error distribution`: should be empty
- `Response time histogram`: p99 should be <100ms

## Test 2: SSE Connection Stability

```bash
# Open 100 concurrent SSE connections
for i in $(seq 1 100); do
  curl -s -N http://localhost:8080/api/v1/documents/test-id/events &
done
wait
```

## Test 3: k6 Script (advanced)

Save as `k6-test.js`:

```javascript
import http from "k6/http";
import { check, sleep } from "k6";

export const options = {
  stages: [
    { duration: "10s", target: 100 },
    { duration: "20s", target: 500 },
    { duration: "10s", target: 0 },
  ],
};

export default function () {
  const res = http.post(
    "http://localhost:8080/api/v1/documents",
    JSON.stringify({ text: "Test document for load testing purposes." }),
    { headers: { "Content-Type": "application/json" } }
  );
  check(res, {
    "status is 202": (r) => r.status === 202,
    "has id": (r) => JSON.parse(r.body).id !== undefined,
  });
  sleep(0.1);
}
```

Run:

```bash
k6 run k6-test.js
```

## Test 4: DLQ Verification

```bash
# 1. Stop the Celery worker to simulate failures
docker compose stop worker

# 2. Submit documents (they will queue up)
for i in $(seq 1 5); do
  curl -X POST http://localhost:8080/api/v1/documents \
    -H "Content-Type: application/json" \
    -d "{\"text\":\"Test doc $i\"}"
done

# 3. Start worker — tasks will fail if worker has issues, land in failed_jobs
docker compose start worker

# 4. Check failed_jobs table
docker compose exec postgres psql -U postgres similarity \
  -c "SELECT * FROM failed_jobs;"

# 5. Requeue
docker compose exec worker python requeue_failed.py
```

## Interpreting Results

| Metric | Target | Notes |
|--------|--------|-------|
| Error rate | 0% | API should never fail on valid input |
| p99 latency | <50ms | POST only does INSERT + RPUSH |
| Timeouts | 0 | Async design means API never blocks on NLP |
| Throughput | >2000 rps | At 500 concurrency |
