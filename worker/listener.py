"""Bridge: BLPOP from Redis doc:queue -> Celery process_document.delay(id)."""
import os
import redis
from tasks import process_document

r = redis.from_url(os.getenv("REDIS_URL", "redis://localhost:6379/0"))
queue = "doc:queue"

if __name__ == "__main__":
    print("Listening on", queue)
    while True:
        _, data = r.blpop(queue, timeout=0)
        if data:
            doc_id = data.decode()
            print("Processing", doc_id)
            process_document.delay(doc_id)
