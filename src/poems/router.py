from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status

from src.exceptions import ErrorResponse
from src.manuscripts.utils import image_url
from src.poems import service
from src.poems.constants import PoemStatus
from src.poems.dependencies import DbDep, PoemDep
from src.poems.schemas import PoemCreate, PoemRead, PoemSummary, PoemUpdate
from src.storage.service import ObjectStorage, get_storage
from src.transcription import service as transcription_service

router = APIRouter(prefix="/poems", tags=["poems"])

StorageDep = Annotated[ObjectStorage, Depends(get_storage)]
NOT_FOUND = {status.HTTP_404_NOT_FOUND: {"model": ErrorResponse, "description": "No such poem"}}


@router.post("", response_model=PoemRead, status_code=status.HTTP_201_CREATED)
async def create_poem(data: PoemCreate, db: DbDep):
    return await service.create(db, data)


@router.get("", response_model=list[PoemSummary])
async def list_poems(request: Request, db: DbDep):
    return [
        PoemSummary(
            id=poem.id,
            title=poem.title,
            status=poem.status,
            page_count=count,
            cover_image_url=image_url(request, cover) if cover else None,
            updated_at=poem.updated_at,
        )
        for poem, count, cover in await service.list_summaries(db)
    ]


@router.get("/{poem_id}", response_model=PoemRead, responses=NOT_FOUND)
async def get_poem(poem: PoemDep):
    return poem


@router.patch("/{poem_id}", response_model=PoemRead, responses=NOT_FOUND)
async def update_poem(data: PoemUpdate, poem: PoemDep, db: DbDep):
    if poem.status == PoemStatus.ARCHIVED and data.status not in (None, PoemStatus.ARCHIVED):
        # Leaving the archive: the poem's content decides where it goes back to, because the
        # status it had before is not kept.
        restored = await transcription_service.content_status(db, poem.id)
        data = data.model_copy(update={"status": restored})
    return await service.update(db, poem, data)


NOT_ARCHIVED = {
    status.HTTP_409_CONFLICT: {"model": ErrorResponse, "description": "The poem is not archived"}
}


@router.delete(
    "/{poem_id}", status_code=status.HTTP_204_NO_CONTENT, responses=NOT_FOUND | NOT_ARCHIVED
)
async def delete_poem(poem: PoemDep, db: DbDep, storage: StorageDep) -> Response:
    await service.delete(db, storage, poem)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
