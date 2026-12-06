import uuid
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.database import get_db
from src.exports import service
from src.exports.models import Export
from src.exports.queue import ExportQueue, get_export_queue
from src.poems import service as poems_service
from src.poems.models import Poem
from src.storage.service import ObjectStorage, get_storage

DbDep = Annotated[AsyncSession, Depends(get_db)]
QueueDep = Annotated[ExportQueue, Depends(get_export_queue)]
StorageDep = Annotated[ObjectStorage, Depends(get_storage)]


async def valid_poem_id(poem_id: uuid.UUID, db: DbDep) -> Poem:
    return await poems_service.get(db, poem_id)


async def valid_export_id(export_id: uuid.UUID, db: DbDep) -> Export:
    return await service.get(db, export_id)


PoemDep = Annotated[Poem, Depends(valid_poem_id)]
ExportDep = Annotated[Export, Depends(valid_export_id)]
