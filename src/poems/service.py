import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.manuscripts import service as manuscripts_service
from src.manuscripts.models import ManuscriptPage
from src.poems.constants import PoemStatus
from src.poems.exceptions import PoemNotArchived, PoemNotFound
from src.poems.models import Poem
from src.poems.schemas import PoemCreate, PoemUpdate
from src.storage.service import ObjectStorage


async def create(db: AsyncSession, data: PoemCreate) -> Poem:
    poem = Poem(title=data.title, status=PoemStatus.DRAFT.value)
    db.add(poem)
    await db.commit()
    await db.refresh(poem)
    return poem


async def list_summaries(db: AsyncSession) -> list[tuple[Poem, int, uuid.UUID | None]]:
    """Most recently updated first, like the library shows them. Each poem comes with its page
    count and first page, counted in SQL (one query)."""
    pages = ManuscriptPage
    page_count = select(func.count(pages.id)).where(pages.poem_id == Poem.id).scalar_subquery()
    first_page_id = (
        select(pages.id)
        .where(pages.poem_id == Poem.id)
        .order_by(pages.page_number)
        .limit(1)
        .scalar_subquery()
    )
    rows = await db.execute(
        select(Poem, page_count, first_page_id).order_by(Poem.updated_at.desc(), Poem.id)
    )
    return [(poem, count, cover) for poem, count, cover in rows]


async def get(db: AsyncSession, poem_id: uuid.UUID) -> Poem:
    poem = await db.get(Poem, poem_id)
    if poem is None:
        raise PoemNotFound
    return poem


async def lock(db: AsyncSession, poem_id: uuid.UUID) -> None:
    """Holds a row lock on the poem until the transaction ends. Whatever changes a poem's
    versions takes it first, so two requests cannot both pick the same version number."""
    await db.execute(select(Poem.id).where(Poem.id == poem_id).with_for_update())


async def update(db: AsyncSession, poem: Poem, data: PoemUpdate) -> Poem:
    changes = data.model_dump(exclude_none=True)
    if "status" in changes:
        changes["status"] = changes["status"].value
    for field, value in changes.items():
        setattr(poem, field, value)
    await db.commit()
    await db.refresh(poem)
    return poem


async def delete(db: AsyncSession, storage: ObjectStorage, poem: Poem) -> None:
    """Deletes the poem, its pages (cascade) and their photos. Only an archived poem: deleting
    is permanent, so the poem is first set aside, where it can still be restored."""
    if poem.status != PoemStatus.ARCHIVED:
        raise PoemNotArchived
    keys = await manuscripts_service.storage_keys_for_poem(db, poem.id)
    await db.delete(poem)
    await db.commit()
    await manuscripts_service.delete_objects(storage, keys)
