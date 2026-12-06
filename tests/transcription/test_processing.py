import uuid

import pytest
from src.transcription import processing
from src.transcription.provider import (
    ProviderError,
    Segment,
    TranscriptionResult,
    TransientProviderError,
)
from tests.helpers import new_page, new_poem, start_job

pytestmark = pytest.mark.asyncio(loop_scope="session")


class FakeProvider:
    name = "fake"

    def __init__(self, *answers: TranscriptionResult | Exception) -> None:
        self.answers = list(answers)
        self.calls = 0

    async def transcribe(self, image: bytes, content_type: str) -> TranscriptionResult:
        self.calls += 1
        answer = self.answers[min(self.calls, len(self.answers)) - 1]
        if isinstance(answer, Exception):
            raise answer
        return answer


def read(text: str, *segments: Segment) -> TranscriptionResult:
    return TranscriptionResult(text=text, segments=list(segments))


async def run(sessions, storage, provider, job: dict) -> None:
    await processing.process(sessions, storage, provider, uuid.UUID(job["id"]))


async def job_of(client, job: dict) -> dict:
    return (await client.get(f"/api/v1/transcription-jobs/{job['id']}")).json()


async def versions(client, poem_id: str) -> list[dict]:
    return (await client.get(f"/api/v1/poems/{poem_id}/transcriptions")).json()


async def test_reading_the_only_page_creates_the_ai_version_for_review(client, sessions, storage):
    poem_id = await new_poem(client)
    job = await start_job(client, await new_page(client, poem_id))
    provider = FakeProvider(read("Marea baja\nsin nombre", Segment("nombre", 0.5, ("hombre",))))

    await run(sessions, storage, provider, job)

    assert (await job_of(client, job))["status"] == "completed"
    [version] = await versions(client, poem_id)
    assert version["version_number"] == 1
    assert version["source"] == "ai"
    assert version["status"] == "draft"
    assert version["content"] == "Marea baja\nsin nombre"
    assert version["uncertain_spans"] == [{"start": 15, "end": 21, "alternatives": ["hombre"]}]
    # There is now something to review.
    assert (await client.get(f"/api/v1/poems/{poem_id}")).json()["status"] == "in_review"


async def test_waits_for_every_page_and_joins_them_in_page_order(client, sessions, storage):
    poem_id = await new_poem(client)
    first = await start_job(client, await new_page(client, poem_id))
    second = await start_job(client, await new_page(client, poem_id))

    # The second page finishes first: no version yet.
    await run(
        sessions, storage, FakeProvider(read("segunda", Segment("segunda", 0.4, ("sega",)))), second
    )
    assert await versions(client, poem_id) == []

    await run(sessions, storage, FakeProvider(read("primera")), first)

    [version] = await versions(client, poem_id)
    assert version["content"] == "primera\n\nsegunda"
    # The doubtful word of page two is found at its place in the joined text.
    span = version["uncertain_spans"][0]
    assert version["content"][span["start"] : span["end"]] == "segunda"


async def test_a_page_without_a_job_yet_holds_the_version_back(client, sessions, storage):
    poem_id = await new_poem(client)
    job = await start_job(client, await new_page(client, poem_id))
    await new_page(client, poem_id)  # never started

    await run(sessions, storage, FakeProvider(read("sola")), job)

    assert await versions(client, poem_id) == []


async def test_a_temporary_failure_puts_the_job_back_in_the_queue_and_is_raised(
    client, sessions, storage
):
    job = await start_job(client, await new_page(client, await new_poem(client)))

    with pytest.raises(TransientProviderError):
        await run(sessions, storage, FakeProvider(TransientProviderError("rate limited")), job)

    assert (await job_of(client, job))["status"] == "queued"  # waiting for the next attempt


async def test_a_job_that_succeeds_on_the_second_attempt_completes(client, sessions, storage):
    poem_id = await new_poem(client)
    job = await start_job(client, await new_page(client, poem_id))
    provider = FakeProvider(TransientProviderError("timeout"), read("ahora sí"))

    with pytest.raises(TransientProviderError):
        await run(sessions, storage, provider, job)
    await run(sessions, storage, provider, job)

    assert (await job_of(client, job))["status"] == "completed"
    assert (await versions(client, poem_id))[0]["content"] == "ahora sí"


async def test_a_permanent_failure_is_recorded_with_a_code_and_no_provider_text(
    client, sessions, storage
):
    job = await start_job(client, await new_page(client, await new_poem(client)))

    await run(sessions, storage, FakeProvider(ProviderError("secret-key-123 rejected")), job)

    failed = await job_of(client, job)
    assert failed["status"] == "failed"
    assert failed["error"] == "TRANSCRIPTION_FAILED"
    assert "secret" not in str(failed)


async def test_an_image_with_no_text_fails_instead_of_creating_an_empty_version(
    client, sessions, storage
):
    poem_id = await new_poem(client)
    job = await start_job(client, await new_page(client, poem_id))

    await run(sessions, storage, FakeProvider(read("  \n ")), job)

    assert (await job_of(client, job))["error"] == "NO_TEXT_FOUND"
    assert await versions(client, poem_id) == []


async def test_a_missing_photo_fails_the_job(client, sessions, storage, caplog):
    poem_id = await new_poem(client)
    page_id = await new_page(client, poem_id)
    job = await start_job(client, page_id)
    pages = (await client.get(f"/api/v1/poems/{poem_id}/pages")).json()
    for page in pages:
        await storage.delete(f"poems/{poem_id}/pages/{page['id']}/original.png")

    await run(sessions, storage, FakeProvider(read("x")), job)

    assert (await job_of(client, job))["error"] == "IMAGE_UNAVAILABLE"
    # The reason is in the log: without it a photo kept elsewhere is hard to find.
    assert "could not open the photo" in caplog.text
    assert f"poems/{poem_id}/pages/" in caplog.text


async def test_running_a_finished_job_again_does_nothing(client, sessions, storage):
    poem_id = await new_poem(client)
    job = await start_job(client, await new_page(client, poem_id))
    provider = FakeProvider(read("una vez"))

    await run(sessions, storage, provider, job)
    await run(sessions, storage, provider, job)  # e.g. the broker redelivered the message

    assert provider.calls == 1
    assert len(await versions(client, poem_id)) == 1


async def test_reading_a_page_again_makes_a_new_version_and_keeps_the_old_one(
    client, sessions, storage
):
    poem_id = await new_poem(client)
    page_id = await new_page(client, poem_id)
    first = await start_job(client, page_id)
    await run(sessions, storage, FakeProvider(read("lectura uno")), first)

    second = await start_job(client, page_id)
    await run(sessions, storage, FakeProvider(read("lectura dos")), second)

    listed = await versions(client, poem_id)
    assert [(v["version_number"], v["content"]) for v in listed] == [
        (2, "lectura dos"),
        (1, "lectura uno"),
    ]


async def test_the_provider_receives_the_page_as_the_author_arranged_it(client, sessions, storage):
    import io

    from PIL import Image

    poem_id = await new_poem(client)
    out = io.BytesIO()
    Image.new("RGB", (200, 100), "white").save(out, format="PNG")
    page = await client.post(
        f"/api/v1/poems/{poem_id}/pages", files={"image": ("p.png", out.getvalue(), "image/png")}
    )
    page_id = page.json()["id"]
    await client.patch(f"/api/v1/pages/{page_id}", json={"rotation": 90})
    job = await start_job(client, page_id)
    seen = {}

    class Spy:
        name = "spy"

        async def transcribe(self, image: bytes, content_type: str) -> TranscriptionResult:
            seen["type"] = content_type
            seen["size"] = Image.open(io.BytesIO(image)).size
            return read("ok")

    await run(sessions, storage, Spy(), job)

    assert seen == {"type": "image/jpeg", "size": (100, 200)}  # turned, and always a JPEG


async def test_a_photo_that_cannot_be_decoded_fails_the_job(client, sessions, storage):
    poem_id = await new_poem(client)
    page_id = await new_page(client, poem_id)
    job = await start_job(client, page_id)
    pages = (await client.get(f"/api/v1/poems/{poem_id}/pages")).json()
    await storage.put(
        f"poems/{poem_id}/pages/{pages[0]['id']}/original.png",
        b"\x89PNG\r\n\x1a\nbroken",
        "image/png",
    )

    await run(sessions, storage, FakeProvider(read("x")), job)

    assert (await job_of(client, job))["error"] == "IMAGE_UNAVAILABLE"
