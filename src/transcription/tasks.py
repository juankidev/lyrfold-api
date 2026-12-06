import asyncio
import uuid

from celery import Task

from src.celery_app import celery_app
from src.transcription import processing
from src.transcription.constants import MAX_RETRIES, RETRY_BASE_SECONDS, ErrorCode
from src.transcription.provider import TransientProviderError


@celery_app.task(bind=True, name="transcription.run_job", max_retries=MAX_RETRIES)
def run_job(self: Task, job_id: str) -> None:
    """Thin wrapper: all the logic is in `processing.py`. Celery tasks are sync, so each run
    gets its own event loop."""
    job = uuid.UUID(job_id)
    try:
        asyncio.run(processing.run(job))
    except TransientProviderError as exc:
        if self.request.retries >= MAX_RETRIES:
            asyncio.run(processing.give_up(job, ErrorCode.PROVIDER_UNAVAILABLE))
            return
        # 30 s, 60 s, 120 s...
        raise self.retry(exc=exc, countdown=RETRY_BASE_SECONDS * 2**self.request.retries) from exc
