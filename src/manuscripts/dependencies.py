import uuid
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.database import get_db
from src.manuscripts import service
from src.manuscripts.models import ManuscriptPage
from src.poems import service as poems_service
from src.poems.models import Poem
from src.storage.service import ObjectStorage, get_storage

DbDep = Annotated[AsyncSession, Depends(get_db)]
StorageDep = Annotated[ObjectStorage, Depends(get_storage)]


async def valid_poem_id(poem_id: uuid.UUID, db: DbDep) -> Poem:
    return await poems_service.get(db, poem_id)


async def valid_page_id(page_id: uuid.UUID, db: DbDep) -> ManuscriptPage:
    return await service.get(db, page_id)


PoemDep = Annotated[Poem, Depends(valid_poem_id)]
PageDep = Annotated[ManuscriptPage, Depends(valid_page_id)]
