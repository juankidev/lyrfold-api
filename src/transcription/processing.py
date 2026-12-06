"""What a worker does with one job. Separate from `service.py` (what the API does), and free of
Celery: `tasks.py` only calls this, so the logic is testable and the runner replaceable."""

import asyncio
import logging
import uuid
from datetime import UTC, datetime

from PIL import Image
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from src.config import settings
from src.manuscripts.models import ManuscriptPage
from src.manuscripts.utils import prepare_image
from src.storage.service import ObjectStorage, StoredObjectNotFound, get_storage
from src.transcription import service
from src.transcription.constants import ErrorCode, JobStatus
from src.transcription.models import TranscriptionJob
from src.transcription.provider import (
    ProviderError,
    ProviderNotConfigured,
    TranscriptionProvider,
    TranscriptionResult,
    TransientProviderError,
)
from src.transcription.providers import get_provider
from src.transcription.utils import build_spans

logger = logging.getLogger(__name__)


def _now() -> datetime:
    return datetime.now(UTC)


async def process(
    sessions: async_sessionmaker[AsyncSession],
    storage: ObjectStorage,
    provider: TranscriptionProvider,
    job_id: uuid.UUID,
) -> None:
    """Reads one page. Safe to run twice for the same job: a finished job is left alone.

    Raises `TransientProviderError` when trying again later may work; the runner decides when.
    Any other failure is recorded on the job and not raised.
    """
    async with sessions() as db:
        job = await db.get(TranscriptionJob, job_id)
        if job is None or job.status in (JobStatus.COMPLETED, JobStatus.FAILED):
            return
        job.status = JobStatus.PROCESSING
        job.attempts += 1
        job.started_at = job.started_at or _now()
        await db.commit()

        page = await db.get(ManuscriptPage, job.page_id)
        if page is None:  # the page was deleted while the job waited
            logger.warning("Job %s: its page no longer exists", job_id)
            await _fail(db, job, ErrorCode.IMAGE_UNAVAILABLE)
            return
        try:
            original = await storage.get(page.storage_key)
            # The model reads the page as the author arranged it (turned, cropped) and smaller:
            # cheaper, and clear of the size limits some providers have.
            image = await asyncio.to_thread(prepare_image, original, page.rotation, _crop(page))
        except (StoredObjectNotFound, OSError, ValueError, Image.DecompressionBombError) as exc:
            # The usual cause: the photo is not where the page says (another storage backend).
            logger.warning(
                "Job %s: could not open the photo %s (%s: %s)",
                job_id,
                page.storage_key,
                type(exc).__name__,
                exc,
            )
            await _fail(db, job, ErrorCode.IMAGE_UNAVAILABLE)
            return

        try:
            result = await provider.transcribe(image, "image/jpeg")
        except TransientProviderError as exc:
            logger.warning("Job %s: the provider is busy, it will be tried again (%s)", job_id, exc)
            job.status = JobStatus.QUEUED  # waiting for the next attempt
            await db.commit()
            raise
        except ProviderError:
            logger.exception("Provider could not read job %s", job_id)
            await _fail(db, job, ErrorCode.TRANSCRIPTION_FAILED)
            return

        text = result.text.strip("\n")
        if not text.strip():
            logger.info("Job %s: the provider found no handwriting", job_id)
            await _fail(db, job, ErrorCode.NO_TEXT_FOUND)
            return

        job.result_text = text
        job.result_spans = build_spans(TranscriptionResult(text=text, segments=result.segments))
        job.status = JobStatus.COMPLETED
        job.error_code = None
        job.finished_at = _now()
        await db.commit()
        await service.assemble_if_ready(db, page.poem_id)


def _crop(page: ManuscriptPage) -> tuple[float, float, float, float] | None:
    if page.crop_x is None:
        return None
    return (page.crop_x, page.crop_y, page.crop_width, page.crop_height)


async def fail(sessions: async_sessionmaker[AsyncSession], job_id: uuid.UUID, code: str) -> None:
    """Gives up on a job (for example after the last retry)."""
    async with sessions() as db:
        job = await db.get(TranscriptionJob, job_id)
        if job is not None and job.status not in (JobStatus.COMPLETED, JobStatus.FAILED):
            await _fail(db, job, code)


async def _fail(db: AsyncSession, job: TranscriptionJob, code: str) -> None:
    job.status = JobStatus.FAILED
    job.error_code = code
    job.finished_at = _now()
    await db.commit()


async def run(job_id: uuid.UUID) -> None:
    """Entry point for the worker process: builds its own engine, because every task runs in
    its own event loop and a connection pool cannot be shared across loops."""
    try:
        provider = get_provider()
    except ProviderNotConfigured as exc:
        # Retrying cannot help until someone sets the key: say so on the job.
        logger.error("Transcription provider is not configured: %s", exc)
        await give_up(job_id, ErrorCode.PROVIDER_NOT_CONFIGURED)
        return
    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    try:
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        await process(sessions, get_storage(), provider, job_id)
    finally:
        await engine.dispose()


async def give_up(job_id: uuid.UUID, code: str) -> None:
    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    try:
        await fail(async_sessionmaker(engine, expire_on_commit=False), job_id, code)
    finally:
        await engine.dispose()
