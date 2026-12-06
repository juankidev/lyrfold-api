import uuid
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.database import get_db
from src.poems import service
from src.poems.models import Poem

DbDep = Annotated[AsyncSession, Depends(get_db)]


async def valid_poem_id(poem_id: uuid.UUID, db: DbDep) -> Poem:
    return await service.get(db, poem_id)


PoemDep = Annotated[Poem, Depends(valid_poem_id)]
