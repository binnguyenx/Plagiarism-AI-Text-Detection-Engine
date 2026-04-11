"""Requeue all failed jobs back into processing pipeline."""
import os
import psycopg
import redis

DB_URL = os.getenv("DATABASE_URL", "postgres://postgres:postgres@localhost:5432/similarity")
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
QUEUE = "doc:queue"


def requeue_all():
    r = redis.from_url(REDIS_URL)
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT DISTINCT doc_id FROM failed_jobs ORDER BY doc_id"
            )
            rows = cur.fetchall()
            if not rows:
                print("No failed jobs to requeue.")
                return

            count = 0
            for (doc_id,) in rows:
                cur.execute(
                    "UPDATE documents SET status = 'processing' WHERE id = %s AND status = 'failed'",
                    (str(doc_id),),
                )
                if cur.rowcount > 0:
                    r.rpush(QUEUE, str(doc_id))
                    count += 1

            cur.execute(
                "DELETE FROM failed_jobs WHERE doc_id IN (SELECT DISTINCT doc_id FROM failed_jobs)"
            )
        conn.commit()
    print(f"Requeued {count} failed jobs.")


if __name__ == "__main__":
    requeue_all()
