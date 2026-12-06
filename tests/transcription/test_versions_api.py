import uuid

import pytest
from httpx import AsyncClient
from src.transcription import processing
from src.transcription.provider import Segment, TranscriptionResult
from tests.helpers import new_page, new_poem, start_job

pytestmark = pytest.mark.asyncio(loop_scope="session")


class OneReading:
    name = "fake"

    async def transcribe(self, image: bytes, content_type: str) -> TranscriptionResult:
        return TranscriptionResult(
            text="Marea baja\nsin nombre", segments=[Segment("nombre", 0.5, ("hombre",))]
        )


async def poem_with_ai_version(client, sessions, storage) -> tuple[str, dict]:
    poem_id = await new_poem(client)
    job = await start_job(client, await new_page(client, poem_id))
    await processing.process(sessions, storage, OneReading(), uuid.UUID(job["id"]))
    [version] = (await client.get(f"/api/v1/poems/{poem_id}/transcriptions")).json()
    return poem_id, version


async def test_editing_what_the_ai_read_keeps_it_and_creates_a_mixed_version(
    client, sessions, storage
):
    poem_id, ai = await poem_with_ai_version(client, sessions, storage)

    response = await client.patch(
        f"/api/v1/transcriptions/{ai['id']}", json={"content": "Marea alta"}
    )

    edited = response.json()
    assert edited["id"] != ai["id"]
    assert edited["version_number"] == 2
    assert edited["source"] == "mixed"
    assert edited["status"] == "draft"
    assert edited["content"] == "Marea alta"
    assert edited["uncertain_spans"] == []  # the offsets no longer match the edited text
    listed = (await client.get(f"/api/v1/poems/{poem_id}/transcriptions")).json()
    assert [v["version_number"] for v in listed] == [2, 1]
    assert listed[1]["content"] == "Marea baja\nsin nombre"  # the AI's reading is untouched


async def test_later_edits_update_the_mixed_version_in_place(client, sessions, storage):
    poem_id, ai = await poem_with_ai_version(client, sessions, storage)
    mixed = (
        await client.patch(f"/api/v1/transcriptions/{ai['id']}", json={"content": "uno"})
    ).json()

    again = (
        await client.patch(f"/api/v1/transcriptions/{mixed['id']}", json={"content": "dos"})
    ).json()

    assert again["id"] == mixed["id"]
    assert again["content"] == "dos"
    assert len((await client.get(f"/api/v1/poems/{poem_id}/transcriptions")).json()) == 2


async def test_saving_the_same_text_changes_nothing(client, sessions, storage):
    poem_id, ai = await poem_with_ai_version(client, sessions, storage)

    await client.patch(f"/api/v1/transcriptions/{ai['id']}", json={"content": ai["content"]})

    assert len((await client.get(f"/api/v1/poems/{poem_id}/transcriptions")).json()) == 1


async def test_marking_as_reviewed_without_changes_keeps_the_ai_version(client, sessions, storage):
    _, ai = await poem_with_ai_version(client, sessions, storage)

    reviewed = (
        await client.patch(f"/api/v1/transcriptions/{ai['id']}", json={"status": "reviewed"})
    ).json()

    assert reviewed["id"] == ai["id"]
    assert reviewed["status"] == "reviewed"
    assert reviewed["source"] == "ai"
    assert reviewed["uncertain_spans"] == ai["uncertain_spans"]


async def test_a_client_cannot_set_final_through_patch(client, sessions, storage):
    _, ai = await poem_with_ai_version(client, sessions, storage)

    response = await client.patch(f"/api/v1/transcriptions/{ai['id']}", json={"status": "final"})

    assert response.status_code == 422


async def test_finalizing_completes_the_poem(client, sessions, storage):
    poem_id, ai = await poem_with_ai_version(client, sessions, storage)

    response = await client.post(f"/api/v1/transcriptions/{ai['id']}/finalize")

    assert response.status_code == 200
    assert response.json()["status"] == "final"
    assert (await client.get(f"/api/v1/poems/{poem_id}")).json()["status"] == "completed"


async def test_a_poem_has_one_final_text(client, sessions, storage):
    poem_id, ai = await poem_with_ai_version(client, sessions, storage)
    await client.post(f"/api/v1/transcriptions/{ai['id']}/finalize")
    mixed = (
        await client.patch(f"/api/v1/transcriptions/{ai['id']}", json={"content": "otra"})
    ).json()

    await client.post(f"/api/v1/transcriptions/{mixed['id']}/finalize")

    statuses = {
        v["version_number"]: v["status"]
        for v in (await client.get(f"/api/v1/poems/{poem_id}/transcriptions")).json()
    }
    assert statuses == {1: "reviewed", 2: "final"}


async def test_a_final_text_stays_final_when_marked_reviewed(client, sessions, storage):
    _, ai = await poem_with_ai_version(client, sessions, storage)
    await client.post(f"/api/v1/transcriptions/{ai['id']}/finalize")

    again = (
        await client.patch(f"/api/v1/transcriptions/{ai['id']}", json={"status": "reviewed"})
    ).json()

    assert again["status"] == "final"


async def test_unknown_versions_and_poems_are_404(client: AsyncClient):
    missing = uuid.uuid4()

    patch = await client.patch(f"/api/v1/transcriptions/{missing}", json={"content": "x"})
    finalize = await client.post(f"/api/v1/transcriptions/{missing}/finalize")
    listed = await client.get(f"/api/v1/poems/{missing}/transcriptions")

    assert patch.status_code == finalize.status_code == listed.status_code == 404
    assert patch.json()["error"]["code"] == "TRANSCRIPTION_NOT_FOUND"
    assert listed.json()["error"]["code"] == "POEM_NOT_FOUND"


async def test_a_poem_without_transcriptions_lists_none(client: AsyncClient):
    poem_id = await new_poem(client)

    assert (await client.get(f"/api/v1/poems/{poem_id}/transcriptions")).json() == []


async def test_deleting_a_poem_deletes_its_versions_and_jobs(client, sessions, storage):
    poem_id, _ = await poem_with_ai_version(client, sessions, storage)
    await client.patch(f"/api/v1/poems/{poem_id}", json={"status": "archived"})

    assert (await client.delete(f"/api/v1/poems/{poem_id}")).status_code == 204
    assert (await client.get(f"/api/v1/poems/{poem_id}/transcriptions")).status_code == 404


# ---- archiving and restoring ------------------------------------------------------------


async def test_restoring_a_poem_with_a_final_text_completes_it(client, sessions, storage):
    poem_id, ai = await poem_with_ai_version(client, sessions, storage)
    await client.post(f"/api/v1/transcriptions/{ai['id']}/finalize")
    await client.patch(f"/api/v1/poems/{poem_id}", json={"status": "archived"})

    response = await client.patch(f"/api/v1/poems/{poem_id}", json={"status": "draft"})

    assert response.json()["status"] == "completed"


async def test_restoring_a_poem_with_a_transcription_puts_it_back_in_review(
    client, sessions, storage
):
    poem_id, _ = await poem_with_ai_version(client, sessions, storage)
    await client.patch(f"/api/v1/poems/{poem_id}", json={"status": "archived"})

    response = await client.patch(f"/api/v1/poems/{poem_id}", json={"status": "draft"})

    assert response.json()["status"] == "in_review"


async def test_restoring_a_poem_without_transcriptions_makes_it_a_draft(client: AsyncClient):
    poem_id = await new_poem(client)
    await client.patch(f"/api/v1/poems/{poem_id}", json={"status": "archived"})

    response = await client.patch(f"/api/v1/poems/{poem_id}", json={"status": "in_review"})

    assert response.json()["status"] == "draft"


async def test_changing_the_status_of_a_poem_that_is_not_archived_is_taken_as_is(
    client: AsyncClient,
):
    poem_id = await new_poem(client)

    response = await client.patch(f"/api/v1/poems/{poem_id}", json={"status": "in_review"})

    assert response.json()["status"] == "in_review"


async def test_archiving_keeps_the_poem_and_its_text(client, sessions, storage):
    poem_id, _ = await poem_with_ai_version(client, sessions, storage)

    response = await client.patch(f"/api/v1/poems/{poem_id}", json={"status": "archived"})

    assert response.json()["status"] == "archived"
    assert len((await client.get(f"/api/v1/poems/{poem_id}/transcriptions")).json()) == 1
