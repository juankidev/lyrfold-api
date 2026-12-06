import uuid
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.database import get_db
from src.manuscripts import service as manuscripts_service
from src.manuscripts.models import ManuscriptPage
from src.poems import service as poems_service
from src.poems.models import Poem
from src.transcription import service
from src.transcription.config import transcription_settings
from src.transcription.models import TranscriptionJob, TranscriptionVersion
from src.transcription.queue import JobQueue, get_job_queue

DbDep = Annotated[AsyncSession, Depends(get_db)]
QueueDep = Annotated[JobQueue, Depends(get_job_queue)]


def provider_name() -> str:
    # Only the name: the API never talks to the provider, so a missing key must not break it.
    return transcription_settings.PROVIDER


ProviderNameDep = Annotated[str, Depends(provider_name)]


async def valid_poem_id(poem_id: uuid.UUID, db: DbDep) -> Poem:
    return await poems_service.get(db, poem_id)


async def valid_page_id(page_id: uuid.UUID, db: DbDep) -> ManuscriptPage:
    return await manuscripts_service.get(db, page_id)


async def valid_job_id(job_id: uuid.UUID, db: DbDep) -> TranscriptionJob:
    return await service.get_job(db, job_id)


async def valid_transcription_id(transcription_id: uuid.UUID, db: DbDep) -> TranscriptionVersion:
    return await service.get_version(db, transcription_id)


PoemDep = Annotated[Poem, Depends(valid_poem_id)]
PageDep = Annotated[ManuscriptPage, Depends(valid_page_id)]
JobDep = Annotated[TranscriptionJob, Depends(valid_job_id)]
VersionDep = Annotated[TranscriptionVersion, Depends(valid_transcription_id)]
