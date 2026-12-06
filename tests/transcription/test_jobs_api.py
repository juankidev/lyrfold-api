import uuid

import pytest
from httpx import AsyncClient
from tests.helpers import new_page, new_poem, start_job

pytestmark = pytest.mark.asyncio(loop_scope="session")


async def test_starting_returns_a_queued_job_and_hands_it_to_the_queue(client, queue):
    page_id = await new_page(client, await new_poem(client))

    response = await client.post(f"/api/v1/pages/{page_id}/transcription-jobs")

    assert response.status_code == 202
    job = response.json()
    assert job["status"] == "queued"
    assert job["page_id"] == page_id
    assert job["error"] is None
    assert queue.enqueued == [uuid.UUID(job["id"])]


async def test_starting_twice_returns_the_same_job_and_does_not_queue_again(client, queue):
    page_id = await new_page(client, await new_poem(client))
    first = await start_job(client, page_id)

    again = await client.post(f"/api/v1/pages/{page_id}/transcription-jobs")

    assert again.status_code == 200
    assert again.json()["id"] == first["id"]
    assert len(queue.enqueued) == 1


async def test_a_page_that_does_not_exist_cannot_be_read(client: AsyncClient):
    response = await client.post(f"/api/v1/pages/{uuid.uuid4()}/transcription-jobs")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "PAGE_NOT_FOUND"


async def test_polls_a_job(client: AsyncClient):
    page_id = await new_page(client, await new_poem(client))
    job = await start_job(client, page_id)

    response = await client.get(f"/api/v1/transcription-jobs/{job['id']}")

    assert response.status_code == 200
    assert response.json() == job


async def test_an_unknown_job_is_a_404(client: AsyncClient):
    response = await client.get(f"/api/v1/transcription-jobs/{uuid.uuid4()}")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "JOB_NOT_FOUND"


async def test_when_the_queue_is_down_the_job_fails_visibly_and_can_be_retried(client, queue):
    page_id = await new_page(client, await new_poem(client))
    queue.error = ConnectionError("broker down")

    failed = await client.post(f"/api/v1/pages/{page_id}/transcription-jobs")

    assert failed.status_code == 503
    assert failed.json()["error"]["code"] == "QUEUE_UNAVAILABLE"
    assert "broker" not in failed.text  # internal details never reach the client

    queue.error = None
    retried = await client.post(f"/api/v1/pages/{page_id}/transcription-jobs")
    assert retried.status_code == 202  # the failed job did not block a new one
    assert retried.json()["status"] == "queued"
