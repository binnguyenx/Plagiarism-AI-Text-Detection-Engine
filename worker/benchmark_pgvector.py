"""Benchmark pgvector cosine search: sequential scan vs IVFFlat index.

Usage:
    python benchmark_pgvector.py          # runs full before/after comparison
    python benchmark_pgvector.py --after  # only measures with existing index

Requires corpus table to be seeded (seed_corpus_10k.py).
"""
import os
import sys
import time
import statistics

import psycopg
from pgvector.psycopg import register_vector

from embedding import embed

DB_URL = os.getenv("DATABASE_URL", "postgres://postgres:postgres@localhost:5432/similarity")
QUERIES = [
    "Machine learning improves classification in production systems.",
    "Deep learning enables image segmentation on edge devices.",
    "Natural language processing supports sentiment analysis.",
    "Reinforcement learning optimizes recommendation systems.",
    "Transformer models accelerate language translation.",
]
WARMUP = 3
RUNS = 50


def run_query(cur, emb_str: str):
    cur.execute(
        """SELECT c.id, 1 - (c.embedding <=> %s::vector) as sim
           FROM corpus c ORDER BY c.embedding <=> %s::vector LIMIT 10""",
        (emb_str, emb_str),
    )
    return cur.fetchall()


def benchmark_pass(conn, emb_strs: list[str], label: str):
    latencies = []
    with conn.cursor() as cur:
        for emb_str in emb_strs:
            for _ in range(WARMUP):
                run_query(cur, emb_str)

            for _ in range(RUNS):
                t0 = time.perf_counter()
                run_query(cur, emb_str)
                latencies.append((time.perf_counter() - t0) * 1000)

    latencies.sort()
    p50 = statistics.median(latencies)
    p95 = latencies[int(len(latencies) * 0.95)]
    avg = statistics.mean(latencies)
    print(f"\n[{label}] queries={len(latencies)}, avg={avg:.2f}ms, p50={p50:.2f}ms, p95={p95:.2f}ms")
    return {"avg": avg, "p50": p50, "p95": p95}


def main():
    after_only = "--after" in sys.argv

    print("Embedding query texts...")
    embs = embed(QUERIES)
    emb_strs = []
    for emb in embs:
        emb_strs.append("[" + ",".join(map(str, emb[:384])) + "]")

    with psycopg.connect(DB_URL) as conn:
        register_vector(conn)

        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM corpus")
            count = cur.fetchone()[0]
            print(f"Corpus size: {count}")

        if not after_only:
            with conn.cursor() as cur:
                cur.execute("DROP INDEX IF EXISTS idx_corpus_embedding")
            conn.commit()
            print("\n--- Sequential scan (no index) ---")
            before = benchmark_pass(conn, emb_strs, "NO INDEX")

        with conn.cursor() as cur:
            print("\nCreating IVFFlat index...")
            t0 = time.perf_counter()
            cur.execute(
                "CREATE INDEX IF NOT EXISTS idx_corpus_embedding "
                "ON corpus USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100)"
            )
            conn.commit()
            print(f"Index created in {time.perf_counter() - t0:.2f}s")

        with conn.cursor() as cur:
            cur.execute("SET ivfflat.probes = 10")

        print("\n--- IVFFlat index ---")
        after = benchmark_pass(conn, emb_strs, "IVFFLAT")

        if not after_only:
            pct_p50 = (1 - after["p50"] / before["p50"]) * 100
            pct_p95 = (1 - after["p95"] / before["p95"]) * 100
            print(f"\n=== Improvement: p50 {pct_p50:+.1f}%, p95 {pct_p95:+.1f}% ===")


if __name__ == "__main__":
    main()
