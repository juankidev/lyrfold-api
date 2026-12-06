import uuid
from typing import Annotated

from fastapi import APIRouter, File, Form, Request, Response, UploadFile, status

from src.exceptions import ErrorResponse
from src.manuscripts import service
from src.manuscripts.constants import MAX_IMAGE_BYTES
from src.manuscripts.dependencies import DbDep, PageDep, PoemDep, StorageDep
from src.manuscripts.models import ManuscriptPage
from src.manuscripts.schemas import Crop, PageRead, PageUpdate
from src.manuscripts.utils import image_url

router = APIRouter(tags=["manuscript pages"])

NOT_FOUND = {status.HTTP_404_NOT_FOUND: {"model": ErrorResponse, "description": "Not found"}}


def to_read(request: Request, page: ManuscriptPage) -> PageRead:
    crop = None
    if page.crop_x is not None:
        crop = Crop(x=page.crop_x, y=page.crop_y, width=page.crop_width, height=page.crop_height)
    return PageRead(
        id=page.id,
        poem_id=page.poem_id,
        page_number=page.page_number,
        original_image_url=image_url(request, page.id),
        created_at=page.created_at,
        rotation=page.rotation,
        crop=crop,
    )


@router.post(
    "/poems/{poem_id}/pages",
    response_model=PageRead,
    status_code=status.HTTP_201_CREATED,
    responses={
        **NOT_FOUND,
        status.HTTP_413_CONTENT_TOO_LARGE: {"model": ErrorResponse},
        status.HTTP_415_UNSUPPORTED_MEDIA_TYPE: {"model": ErrorResponse},
    },
)
async def add_page(
    request: Request,
    poem: PoemDep,
    db: DbDep,
    storage: StorageDep,
    image: Annotated[UploadFile, File()],
    replaces: Annotated[uuid.UUID | None, Form()] = None,
):
    # Read one byte past the limit, so an oversized file is refused without loading all of it.
    data = await image.read(MAX_IMAGE_BYTES + 1)
    page = await service.add(db, storage, poem.id, data, replaces)
    return to_read(request, page)


@router.get("/poems/{poem_id}/pages", response_model=list[PageRead], responses=NOT_FOUND)
async def list_pages(request: Request, poem: PoemDep, db: DbDep):
    return [to_read(request, page) for page in await service.list_for_poem(db, poem.id)]


@router.patch("/pages/{page_id}", response_model=PageRead, responses=NOT_FOUND)
async def update_page(request: Request, data: PageUpdate, page: PageDep, db: DbDep):
    return to_read(request, await service.update(db, page, data))


@router.delete("/pages/{page_id}", status_code=status.HTTP_204_NO_CONTENT, responses=NOT_FOUND)
async def delete_page(page: PageDep, db: DbDep, storage: StorageDep) -> Response:
    await service.remove(db, storage, page)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/pages/{page_id}/image", responses=NOT_FOUND, response_class=Response)
async def get_page_image(page: PageDep, storage: StorageDep) -> Response:
    data = await service.read_image(storage, page)
    return Response(
        content=data,
        media_type=page.content_type,
        headers={
            # The original never changes, so browsers may keep it; but it is the user's own.
            "Cache-Control": "private, max-age=31536000, immutable",
            "X-Content-Type-Options": "nosniff",
        },
    )
