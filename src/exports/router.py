from fastapi import APIRouter, Request, Response, status

from src.exceptions import ErrorResponse
from src.exports import service
from src.exports.constants import MEDIA_TYPES, ExportFormat
from src.exports.dependencies import DbDep, ExportDep, PoemDep, QueueDep, StorageDep
from src.exports.models import Export
from src.exports.schemas import ExportCreate, ExportRead

router = APIRouter(tags=["exports"])

NOT_FOUND = {status.HTTP_404_NOT_FOUND: {"model": ErrorResponse, "description": "Not found"}}


def to_read(request: Request, export: Export) -> ExportRead:
    ready = export.status == "ready"
    return ExportRead(
        id=export.id,
        poem_id=export.poem_id,
        format=export.format,
        status=export.status,
        download_url=str(request.url_for("download_export", export_id=str(export.id)))
        if ready
        else None,
        filename=export.filename if ready else None,
        error=export.error_code,
    )


@router.post(
    "/poems/{poem_id}/exports",
    response_model=ExportRead,
    status_code=status.HTTP_202_ACCEPTED,
    responses={
        **NOT_FOUND,
        status.HTTP_409_CONFLICT: {"model": ErrorResponse, "description": "Nothing to export"},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
    summary="Prepare a DOCX or PDF of the poem",
)
async def create_export(
    request: Request, data: ExportCreate, poem: PoemDep, db: DbDep, queue: QueueDep
):
    return to_read(request, await service.create(db, queue, poem.id, data))


@router.get("/exports/{export_id}", response_model=ExportRead, responses=NOT_FOUND)
async def get_export(request: Request, export: ExportDep):
    return to_read(request, export)


@router.get("/exports/{export_id}/download", response_class=Response, responses=NOT_FOUND)
async def download_export(export: ExportDep, storage: StorageDep) -> Response:
    data = await service.read_file(storage, export)
    return Response(
        content=data,
        media_type=MEDIA_TYPES[ExportFormat(export.format)],
        headers={
            "Content-Disposition": f'attachment; filename="{export.filename}"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
