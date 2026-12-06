import logging
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.manuscripts.constants import EXTENSION_BY_CONTENT_TYPE, MAX_IMAGE_BYTES
from src.manuscripts.exceptions import (
    ImageEmpty,
    ImageTooLarge,
    ImageTypeNotSupported,
    ImageUnavailable,
    PageNotFound,
    PageNumberOutOfRange,
    ReplacedPageInvalid,
)
from src.manuscripts.models import ManuscriptPage
from src.manuscripts.schemas import PageUpdate
from src.manuscripts.utils import original_key, sniff_image_type
from src.storage.service import ObjectStorage, StoredObjectNotFound

logger = logging.getLogger(__name__)


async def list_for_poem(db: AsyncSession, poem_id: uuid.UUID) -> list[ManuscriptPage]:
    result = await db.scalars(
        select(ManuscriptPage)
        .where(ManuscriptPage.poem_id == poem_id)
        .order_by(ManuscriptPage.page_number)
    )
    return list(result)


async def get(db: AsyncSession, page_id: uuid.UUID) -> ManuscriptPage:
    page = await db.get(ManuscriptPage, page_id)
    if page is None:
        raise PageNotFound
    return page


def validate_image(data: bytes) -> str:
    """Returns the content type, or raises. Looks at the bytes, not at what the client says."""
    if not data:
        raise ImageEmpty
    if len(data) > MAX_IMAGE_BYTES:
        raise ImageTooLarge
    content_type = sniff_image_type(data)
    if content_type is None:
        raise ImageTypeNotSupported
    return content_type


async def add(
    db: AsyncSession,
    storage: ObjectStorage,
    poem_id: uuid.UUID,
    data: bytes,
    replaces: uuid.UUID | None = None,
) -> ManuscriptPage:
    """Stores a new photo as the poem's last page, or in the place of `replaces`.

    A replaced page is removed from the poem, but its photo is never overwritten: the new
    one is a new page with its own original.
    """
    content_type = validate_image(data)
    pages = await list_for_poem(db, poem_id)

    replaced = None
    if replaces is not None:
        replaced = next((p for p in pages if p.id == replaces), None)
        if replaced is None:
            raise ReplacedPageInvalid

    page_id = uuid.uuid4()
    key = original_key(poem_id, page_id, EXTENSION_BY_CONTENT_TYPE[content_type])
    page = ManuscriptPage(
        id=page_id,
        poem_id=poem_id,
        page_number=replaced.page_number if replaced else len(pages) + 1,
        storage_key=key,
        content_type=content_type,
        size_bytes=len(data),
        rotation=0,
    )

    await storage.put(key, data, content_type)
    try:
        if replaced is not None:
            await db.delete(replaced)
            await db.flush()
        db.add(page)
        await db.commit()
    except Exception:
        # Do not leave a photo nobody points to.
        await db.rollback()
        await storage.delete(key)
        raise
    await db.refresh(page)

    if replaced is not None:
        await _delete_object(storage, replaced.storage_key)
    return page


async def update(db: AsyncSession, page: ManuscriptPage, data: PageUpdate) -> ManuscriptPage:
    if data.rotation is not None:
        page.rotation = data.rotation

    if "crop" in data.model_fields_set:
        crop = data.crop
        page.crop_x = crop.x if crop else None
        page.crop_y = crop.y if crop else None
        page.crop_width = crop.width if crop else None
        page.crop_height = crop.height if crop else None

    if data.page_number is not None and data.page_number != page.page_number:
        await _move(db, page, data.page_number)

    await db.commit()
    await db.refresh(page)
    return page


async def _move(db: AsyncSession, page: ManuscriptPage, page_number: int) -> None:
    pages = await list_for_poem(db, page.poem_id)
    if page_number > len(pages):
        raise PageNumberOutOfRange
    pages.remove(page)
    pages.insert(page_number - 1, page)
    for number, item in enumerate(pages, start=1):
        item.page_number = number


async def remove(db: AsyncSession, storage: ObjectStorage, page: ManuscriptPage) -> None:
    """Deletes the page and its photo. The pages after it move up."""
    key = page.storage_key
    others = [p for p in await list_for_poem(db, page.poem_id) if p.id != page.id]
    await db.delete(page)
    await db.flush()
    for number, item in enumerate(others, start=1):
        item.page_number = number
    await db.commit()
    await _delete_object(storage, key)


async def storage_keys_for_poem(db: AsyncSession, poem_id: uuid.UUID) -> list[str]:
    result = await db.scalars(
        select(ManuscriptPage.storage_key).where(ManuscriptPage.poem_id == poem_id)
    )
    return list(result)


async def delete_objects(storage: ObjectStorage, keys: list[str]) -> None:
    for key in keys:
        await _delete_object(storage, key)


async def read_image(storage: ObjectStorage, page: ManuscriptPage) -> bytes:
    try:
        return await storage.get(page.storage_key)
    except StoredObjectNotFound as exc:
        raise ImageUnavailable from exc


async def _delete_object(storage: ObjectStorage, key: str) -> None:
    """The database is the source of truth: if the object cannot be removed, report it and
    carry on instead of failing a request whose change was already saved."""
    try:
        await storage.delete(key)
    except Exception:
        logger.exception("Could not delete stored object %s", key)
