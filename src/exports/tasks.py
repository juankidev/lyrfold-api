import asyncio
import uuid

from src.celery_app import celery_app
from src.exports import processing


@celery_app.task(name="exports.run_export")
def run_export(export_id: str) -> None:
    """Thin wrapper: the logic is in `processing.py`. An export is cheap to redo, so there is
    no retry policy: a failure is recorded on the export and the user asks again."""
    asyncio.run(processing.run(uuid.UUID(export_id)))
