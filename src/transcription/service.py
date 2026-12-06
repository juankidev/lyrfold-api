import logging
import uuid

from fastapi.concurrency import run_in_threadpool
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.manuscripts import service as manuscripts_service
from src.manuscripts.models import ManuscriptPage
from src.poems import service as poems_service
from src.poems.constants import PoemStatus
from src.transcription.constants import (
    PAGE_SEPARATOR,
    ErrorCode,
    JobStatus,
    VersionSource,
    VersionStatus,
)
from src.transcription.exceptions import JobNotFound, QueueUnavailable, TranscriptionNotFound
from src.transcription.models import TranscriptionJob, TranscriptionVersion
from src.transcription.queue import JobQueue
from src.transcription.schemas import TranscriptionUpdate
from src.transcription.utils import shift_spans

logger = logging.getLogger(__name__)

ACTIVE = (JobStatus.QUEUED, JobStatus.PROCESSING)


# ---- jobs -------------------------------------------------------------------------------


async def get_job(db: AsyncSession, job_id: uuid.UUID) -> TranscriptionJob:
    job = await db.get(TranscriptionJob, job_id)
    if job is None:
        raise JobNotFound
    return job


async def _active_job(db: AsyncSession, page_id: uuid.UUID) -> TranscriptionJob | None:
    return await db.scalar(
        select(TranscriptionJob).where(
            TranscriptionJob.page_id == page_id, TranscriptionJob.status.in_(ACTIVE)
        )
    )


async def start_job(
    db: AsyncSession, queue: JobQueue, page: ManuscriptPage, provider_name: str
) -> tuple[TranscriptionJob, bool]:
    """Starts reading a page. Returns the job and whether it is new.

    A page that already has a queued or running job gets that job back, so reloading the
    screen or double clicking cannot duplicate the work (or its cost).
    """
    existing = await _active_job(db, page.id)
    if existing is not None:
        return existing, False

    job = TranscriptionJob(page_id=page.id, status=JobStatus.QUEUED, provider=provider_name)
    db.add(job)
    try:
        await db.commit()
    except IntegrityError:
        # Another request created it between our check and our insert.
        await db.rollback()
        existing = await _active_job(db, page.id)
        if existing is None:
            raise
        return existing, False
    await db.refresh(job)

    try:
        await run_in_threadpool(queue.enqueue, job.id)  # a network call to the broker
    except Exception as exc:
        logger.exception("Could not hand job %s to the queue", job.id)
        # Nobody will ever run it: say so instead of leaving it "queued" forever.
        job.status = JobStatus.FAILED
        job.error_code = ErrorCode.QUEUE_UNAVAILABLE
        await db.commit()
        raise QueueUnavailable from exc
    return job, True


# ---- versions ---------------------------------------------------------------------------


async def list_versions(db: AsyncSession, poem_id: uuid.UUID) -> list[TranscriptionVersion]:
    """Newest first."""
    result = await db.scalars(
        select(TranscriptionVersion)
        .where(TranscriptionVersion.poem_id == poem_id)
        .order_by(TranscriptionVersion.version_number.desc())
    )
    return list(result)


async def get_version(db: AsyncSession, version_id: uuid.UUID) -> TranscriptionVersion:
    version = await db.get(TranscriptionVersion, version_id)
    if version is None:
        raise TranscriptionNotFound
    return version


async def _next_number(db: AsyncSession, poem_id: uuid.UUID) -> int:
    current = await db.scalar(
        select(func.max(TranscriptionVersion.version_number)).where(
            TranscriptionVersion.poem_id == poem_id
        )
    )
    return (current or 0) + 1


async def assemble_if_ready(db: AsyncSession, poem_id: uuid.UUID) -> TranscriptionVersion | None:
    """Creates the poem's AI version once every page has been read.

    The newest job of each page counts. Nothing happens while any page has no job yet, is
    still running or failed, or when every one of those jobs was already assembled. Runs
    under a lock on the poem, so two pages finishing together create one version, not two.
    """
    await poems_service.lock(db, poem_id)

    pages = await manuscripts_service.list_for_poem(db, poem_id)
    if not pages:
        return None
    jobs = await db.scalars(
        select(TranscriptionJob)
        .where(TranscriptionJob.page_id.in_([p.id for p in pages]))
        .order_by(TranscriptionJob.created_at, TranscriptionJob.id)
    )
    latest: dict[uuid.UUID, TranscriptionJob] = {job.page_id: job for job in jobs}

    ordered = [latest.get(page.id) for page in pages]
    if any(job is None or job.status != JobStatus.COMPLETED for job in ordered):
        return None
    ready = [job for job in ordered if job is not None]
    if all(job.assembled_version_id is not None for job in ready):
        return None

    content = ""
    spans: list[dict] = []
    for index, job in enumerate(ready):
        if index:
            content += PAGE_SEPARATOR
        spans += shift_spans(job.result_spans or [], len(content))
        content += job.result_text or ""

    version = TranscriptionVersion(
        poem_id=poem_id,
        version_number=await _next_number(db, poem_id),
        content=content,
        status=VersionStatus.DRAFT,
        source=VersionSource.AI,
        uncertain_spans=spans,
    )
    db.add(version)
    await db.flush()
    for job in ready:
        job.assembled_version_id = version.id

    poem = await poems_service.get(db, poem_id)
    if poem.status == PoemStatus.DRAFT:
        poem.status = PoemStatus.IN_REVIEW.value  # there is now something to review
    await db.commit()
    await db.refresh(version)
    return version


async def update_version(
    db: AsyncSession, version: TranscriptionVersion, data: TranscriptionUpdate
) -> TranscriptionVersion:
    """Edits a version.

    Changing the text of what the AI read does not overwrite it: it creates a new `mixed`
    version, so the original reading is always kept (spec, "every transformation should be
    traceable"). Later edits update that version in place. The offsets of the doubtful words
    no longer match edited text, so the new version has none.
    """
    await poems_service.lock(db, version.poem_id)
    await db.refresh(version)

    changed = data.content is not None and data.content != version.content
    if changed and version.source == VersionSource.AI:
        version = TranscriptionVersion(
            poem_id=version.poem_id,
            version_number=await _next_number(db, version.poem_id),
            content=data.content,
            status=VersionStatus.DRAFT,
            source=VersionSource.MIXED,
            uncertain_spans=[],
        )
        db.add(version)
    elif changed:
        version.content = data.content
        version.uncertain_spans = []

    # A final text stays final; "reviewed" only moves a draft forward.
    if data.status == "reviewed" and version.status == VersionStatus.DRAFT:
        version.status = VersionStatus.REVIEWED

    await db.commit()
    await db.refresh(version)
    return version


async def content_status(db: AsyncSession, poem_id: uuid.UUID) -> PoemStatus:
    """The status a poem's content implies: completed with a final text, in review with any
    transcription, a draft otherwise. Used when a poem leaves the archive, which forgets the
    status it had."""
    total = await db.scalar(
        select(func.count())
        .select_from(TranscriptionVersion)
        .where(TranscriptionVersion.poem_id == poem_id)
    )
    final = await db.scalar(
        select(func.count())
        .select_from(TranscriptionVersion)
        .where(
            TranscriptionVersion.poem_id == poem_id,
            TranscriptionVersion.status == VersionStatus.FINAL,
        )
    )
    if final:
        return PoemStatus.COMPLETED
    return PoemStatus.IN_REVIEW if total else PoemStatus.DRAFT


async def finalize(db: AsyncSession, version: TranscriptionVersion) -> TranscriptionVersion:
    """Makes this version the poem's final text and completes the poem. The previous final
    version, if any, goes back to `reviewed`: a poem has one final text."""
    await poems_service.lock(db, version.poem_id)
    await db.refresh(version)

    others = await db.scalars(
        select(TranscriptionVersion).where(
            TranscriptionVersion.poem_id == version.poem_id,
            TranscriptionVersion.status == VersionStatus.FINAL,
            TranscriptionVersion.id != version.id,
        )
    )
    for other in others:
        other.status = VersionStatus.REVIEWED
    version.status = VersionStatus.FINAL

    poem = await poems_service.get(db, version.poem_id)
    poem.status = PoemStatus.COMPLETED.value
    await db.commit()
    await db.refresh(version)
    return version


async def text_for_export(db: AsyncSession, poem_id: uuid.UUID) -> TranscriptionVersion | None:
    """The version a document is made from: the final text if there is one, otherwise the
    newest version. None while the poem has no text at all."""
    result = await db.scalars(
        select(TranscriptionVersion)
        .where(TranscriptionVersion.poem_id == poem_id)
        .order_by(
            (TranscriptionVersion.status == VersionStatus.FINAL).desc(),
            TranscriptionVersion.version_number.desc(),
        )
        .limit(1)
    )
    return result.first()
