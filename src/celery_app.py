from celery import Celery

from src.config import settings

celery_app = Celery(
    "lyrfold",
    broker=settings.REDIS_URL,
    include=["src.transcription.tasks", "src.exports.tasks"],
)
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    # Run the task only after it ends, so a worker that dies mid-job gets it redelivered.
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    # One long job per worker slot at a time: transcription is slow, not CPU-bound.
    worker_prefetch_multiplier=1,
    # State lives in PostgreSQL (the job row), not in a Celery result backend.
    task_ignore_result=True,
    broker_connection_retry_on_startup=True,
    timezone="UTC",
)
