import os
from celery import Celery

redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
app = Celery(
    "worker",
    broker=redis_url,
    backend=redis_url,
    include=["tasks"],
)
app.conf.task_default_queue = "celery"
app.conf.broker_connection_retry_on_startup = True
app.conf.task_acks_late = True
app.conf.task_reject_on_worker_lost = True
app.conf.worker_prefetch_multiplier = 1
