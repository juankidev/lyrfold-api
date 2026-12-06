"""What a worker does with one export. Free of Celery, like `transcription/processing.py`."""

import logging
import uuid

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from src.config import settings
from src.exports.constants import MEDIA_TYPES, ErrorCode, ExportFormat, ExportStatus
from src.exports.document import DocumentData, PageImage, labels_for, split_stanzas
from src.exports.models import Export
from src.exports.render_docx import render_docx
from src.exports.render_pdf import render_pdf
from src.exports.utils import export_key, safe_filename
from src.manuscripts import service as manuscripts_service
from src.manuscripts.utils import prepare_image
from src.poems.models import Poem
from src.storage.service import ObjectStorage, StoredObjectNotFound, get_storage
from src.transcription import service as transcription_service

logger = logging.getLogger(__name__)

RENDERERS = {ExportFormat.DOCX: render_docx, ExportFormat.PDF: render_pdf}


async def _build_document(db: AsyncSession, storage: ObjectStorage, export: Export) -> DocumentData:
    poem = await db.get(Poem, export.poem_id)
    version = await transcription_service.text_for_export(db, export.poem_id)
    if poem is None or version is None:
        raise LookupError("poem or text is gone")
    labels = labels_for(export.language)

    pages: list[PageImage] = []
    if export.include_original_pages:
        for page in await manuscripts_service.list_for_poem(db, export.poem_id):
            crop = None
            if page.crop_x is not None:
                crop = (page.crop_x, page.crop_y, page.crop_width, page.crop_height)
            original = await manuscripts_service.read_image(storage, page)
            pages.append(
                PageImage(
                    caption=labels["page"].format(number=page.page_number),
                    jpeg=prepare_image(original, page.rotation, crop),
                )
            )

    return DocumentData(
        title=poem.title or labels["untitled"],
        stanzas=split_stanzas(version.content),
        manuscript_heading=labels["manuscript"],
        pages=pages,
    )


async def process(
    sessions: async_sessionmaker[AsyncSession], storage: ObjectStorage, export_id: uuid.UUID
) -> None:
    """Builds the file and stores it. A failure is recorded on the export, never raised: it is
    cheap to ask again. Running a finished export again does nothing."""
    async with sessions() as db:
        export = await db.get(Export, export_id)
        if export is None or export.status != ExportStatus.PENDING:
            return
        try:
            document = await _build_document(db, storage, export)
            fmt = ExportFormat(export.format)
            data = RENDERERS[fmt](document)
            key = export_key(export.poem_id, export.id, fmt.value)
            await storage.put(key, data, MEDIA_TYPES[fmt])
        except (LookupError, StoredObjectNotFound) as exc:
            logger.warning(
                "Export %s: nothing to export (%s: %s)", export_id, type(exc).__name__, exc
            )
            await _fail(db, export, ErrorCode.NOTHING_TO_EXPORT)
        except Exception:
            logger.exception("Export %s failed", export_id)
            await _fail(db, export, ErrorCode.EXPORT_FAILED)
        else:
            export.storage_key = key
            export.filename = safe_filename(document.title, fmt.value)
            export.status = ExportStatus.READY
            export.error_code = None
            await db.commit()


async def _fail(db: AsyncSession, export: Export, code: str) -> None:
    export.status = ExportStatus.FAILED
    export.error_code = code
    await db.commit()


async def run(export_id: uuid.UUID) -> None:
    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    try:
        await process(async_sessionmaker(engine, expire_on_commit=False), get_storage(), export_id)
    finally:
        await engine.dispose()
