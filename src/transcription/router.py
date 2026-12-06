from fastapi import APIRouter, Response, status

from src.exceptions import ErrorResponse
from src.transcription import service
from src.transcription.dependencies import (
    DbDep,
    JobDep,
    PageDep,
    PoemDep,
    ProviderNameDep,
    QueueDep,
    VersionDep,
)
from src.transcription.schemas import JobRead, TranscriptionRead, TranscriptionUpdate

router = APIRouter(tags=["transcription"])

NOT_FOUND = {status.HTTP_404_NOT_FOUND: {"model": ErrorResponse, "description": "Not found"}}


def to_job(job) -> JobRead:
    return JobRead(id=job.id, page_id=job.page_id, status=job.status, error=job.error_code)


@router.post(
    "/pages/{page_id}/transcription-jobs",
    response_model=JobRead,
    status_code=status.HTTP_202_ACCEPTED,
    responses={
        **NOT_FOUND,
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
    summary="Start reading a page",
    description=(
        "Returns at once with a job to poll. If the page already has a queued or running "
        "job, that job is returned (200) instead of starting another."
    ),
)
async def start_job(
    page: PageDep, db: DbDep, queue: QueueDep, provider_name: ProviderNameDep, response: Response
):
    job, created = await service.start_job(db, queue, page, provider_name)
    if not created:
        response.status_code = status.HTTP_200_OK
    return to_job(job)


@router.get("/transcription-jobs/{job_id}", response_model=JobRead, responses=NOT_FOUND)
async def get_job(job: JobDep):
    return to_job(job)


@router.get(
    "/poems/{poem_id}/transcriptions",
    response_model=list[TranscriptionRead],
    responses=NOT_FOUND,
    summary="Every version of the poem's text, newest first",
)
async def list_transcriptions(poem: PoemDep, db: DbDep):
    return await service.list_versions(db, poem.id)


@router.patch(
    "/transcriptions/{transcription_id}", response_model=TranscriptionRead, responses=NOT_FOUND
)
async def update_transcription(data: TranscriptionUpdate, version: VersionDep, db: DbDep):
    return await service.update_version(db, version, data)


@router.post(
    "/transcriptions/{transcription_id}/finalize",
    response_model=TranscriptionRead,
    responses=NOT_FOUND,
)
async def finalize_transcription(version: VersionDep, db: DbDep):
    return await service.finalize(db, version)
