import uuid
from typing import Protocol


class JobQueue(Protocol):
    """Where transcription jobs are handed to a worker. The domain only knows this; Celery is
    one implementation, so another runner would replace this file and `tasks.py`."""

    def enqueue(self, job_id: uuid.UUID) -> None: ...


class CeleryJobQueue:
    def enqueue(self, job_id: uuid.UUID) -> None:
        # Imported here so the API can start (and tests run) without a broker connection.
        from src.transcription.tasks import run_job

        run_job.delay(str(job_id))


def get_job_queue() -> JobQueue:
    """FastAPI dependency. Tests replace it with a fake that records the ids."""
    return CeleryJobQueue()
