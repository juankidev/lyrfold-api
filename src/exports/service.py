import logging
import uuid

from fastapi.concurrency import run_in_threadpool
from sqlalchemy.ext.asyncio import AsyncSession

from src.exports.constants import ErrorCode, ExportStatus
from src.exports.exceptions import (
    ExportNotFound,
    ExportNotReady,
    ExportQueueUnavailable,
    NothingToExport,
)
from src.exports.models import Export
from src.exports.queue import ExportQueue
from src.exports.schemas import ExportCreate
from src.storage.service import ObjectStorage, StoredObjectNotFound
from src.transcription import service as transcription_service

logger = logging.getLogger(__name__)


async def get(db: AsyncSession, export_id: uuid.UUID) -> Export:
    export = await db.get(Export, export_id)
    if export is None:
        raise ExportNotFound
    return export


async def create(
    db: AsyncSession, queue: ExportQueue, poem_id: uuid.UUID, data: ExportCreate
) -> Export:
    """Asks for a document. It is prepared in the background: poll the export until it is
    `ready` or `failed`."""
    if await transcription_service.text_for_export(db, poem_id) is None:
        raise NothingToExport

    export = Export(
        poem_id=poem_id,
        format=data.format.value,
        include_original_pages=data.include_original_pages,
        language=data.language,
        status=ExportStatus.PENDING,
    )
    db.add(export)
    await db.commit()
    await db.refresh(export)

    try:
        await run_in_threadpool(queue.enqueue, export.id)
    except Exception as exc:
        logger.exception("Could not hand export %s to the queue", export.id)
        export.status = ExportStatus.FAILED
        export.error_code = ErrorCode.QUEUE_UNAVAILABLE
        await db.commit()
        raise ExportQueueUnavailable from exc
    return export


async def read_file(storage: ObjectStorage, export: Export) -> bytes:
    if export.status != ExportStatus.READY or export.storage_key is None:
        raise ExportNotReady
    try:
        return await storage.get(export.storage_key)
    except StoredObjectNotFound as exc:
        raise ExportNotReady from exc
