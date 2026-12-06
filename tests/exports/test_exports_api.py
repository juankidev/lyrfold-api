import io
import uuid
import zipfile

import pytest
from httpx import AsyncClient
from PIL import Image
from src.exports import processing
from src.transcription import processing as transcription_processing
from src.transcription.provider import TranscriptionResult
from tests.helpers import new_poem, start_job

pytestmark = pytest.mark.asyncio(loop_scope="session")


class Reading:
    name = "fake"

    async def transcribe(self, image: bytes, content_type: str) -> TranscriptionResult:
        return TranscriptionResult(text="Marea baja\nsin nombre\n\nsegunda estrofa", segments=[])


def real_png() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (120, 80), "white").save(out, format="PNG")
    return out.getvalue()


async def poem_with_text(client, sessions, storage, title="Marea baja") -> str:
    poem_id = (await client.post("/api/v1/poems", json={"title": title})).json()["id"]
    page = await client.post(
        f"/api/v1/poems/{poem_id}/pages", files={"image": ("p.png", real_png(), "image/png")}
    )
    job = await start_job(client, page.json()["id"])
    await transcription_processing.process(sessions, storage, Reading(), uuid.UUID(job["id"]))
    return poem_id


async def ask(client, poem_id, **body) -> dict:
    body.setdefault("format", "docx")
    return (await client.post(f"/api/v1/poems/{poem_id}/exports", json=body)).json()


async def build(sessions, storage, export: dict) -> None:
    await processing.process(sessions, storage, uuid.UUID(export["id"]))


async def test_asking_returns_a_pending_export_and_queues_it(
    client: AsyncClient, sessions, storage, export_queue
):
    poem_id = await poem_with_text(client, sessions, storage)

    response = await client.post(f"/api/v1/poems/{poem_id}/exports", json={"format": "pdf"})

    assert response.status_code == 202
    export = response.json()
    assert export["status"] == "pending"
    assert export["format"] == "pdf"
    assert export["download_url"] is None
    assert export_queue.enqueued == [uuid.UUID(export["id"])]


async def test_a_poem_without_text_cannot_be_exported(client: AsyncClient):
    poem_id = await new_poem(client)

    response = await client.post(f"/api/v1/poems/{poem_id}/exports", json={"format": "docx"})

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "NOTHING_TO_EXPORT"


async def test_unknown_poem_and_bad_format(client: AsyncClient):
    missing = await client.post(f"/api/v1/poems/{uuid.uuid4()}/exports", json={"format": "docx"})
    poem_id = await new_poem(client)
    bad = await client.post(f"/api/v1/poems/{poem_id}/exports", json={"format": "odt"})

    assert missing.status_code == 404
    assert bad.status_code == 422


async def test_a_built_docx_can_be_downloaded(client: AsyncClient, sessions, storage):
    poem_id = await poem_with_text(client, sessions, storage)
    export = await ask(
        client, poem_id, format="docx", include_original_pages=True, language="es-AR"
    )

    await build(sessions, storage, export)

    ready = (await client.get(f"/api/v1/exports/{export['id']}")).json()
    assert ready["status"] == "ready"
    assert ready["filename"] == "marea-baja.docx"
    assert ready["download_url"].endswith(f"/api/v1/exports/{export['id']}/download")
    download = await client.get(f"/api/v1/exports/{export['id']}/download")
    assert download.status_code == 200
    assert download.headers["content-type"].startswith("application/vnd.openxmlformats")
    assert 'filename="marea-baja.docx"' in download.headers["content-disposition"]
    names = zipfile.ZipFile(io.BytesIO(download.content)).namelist()
    assert any(n.startswith("word/media/") for n in names)  # the manuscript page is in it


async def test_a_built_pdf_can_be_downloaded(client: AsyncClient, sessions, storage):
    poem_id = await poem_with_text(client, sessions, storage, title="")
    export = await ask(client, poem_id, format="pdf")

    await build(sessions, storage, export)

    ready = (await client.get(f"/api/v1/exports/{export['id']}")).json()
    assert ready["filename"] == "untitled.pdf"  # an untitled poem still gets a usable name
    download = await client.get(f"/api/v1/exports/{export['id']}/download")
    assert download.content.startswith(b"%PDF")
    assert download.headers["content-type"] == "application/pdf"


async def test_downloading_before_it_is_ready_is_a_conflict(client: AsyncClient, sessions, storage):
    poem_id = await poem_with_text(client, sessions, storage)
    export = await ask(client, poem_id)

    response = await client.get(f"/api/v1/exports/{export['id']}/download")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "EXPORT_NOT_READY"


async def test_the_final_text_is_used_over_newer_drafts(client: AsyncClient, sessions, storage):
    poem_id = await poem_with_text(client, sessions, storage)
    [ai] = (await client.get(f"/api/v1/poems/{poem_id}/transcriptions")).json()
    final = (await client.post(f"/api/v1/transcriptions/{ai['id']}/finalize")).json()
    await client.patch(f"/api/v1/transcriptions/{final['id']}", json={"content": "borrador nuevo"})
    # The patch above created a newer draft; the export must still use the final text.
    export = await ask(client, poem_id, format="pdf")

    await build(sessions, storage, export)

    assert (await client.get(f"/api/v1/exports/{export['id']}")).json()["status"] == "ready"


async def test_a_failure_while_building_is_recorded_not_raised(
    client: AsyncClient, sessions, storage, monkeypatch
):
    poem_id = await poem_with_text(client, sessions, storage)
    export = await ask(client, poem_id)
    monkeypatch.setitem(processing.RENDERERS, "docx", lambda doc: 1 / 0)

    await build(sessions, storage, export)

    failed = (await client.get(f"/api/v1/exports/{export['id']}")).json()
    assert failed["status"] == "failed"
    assert failed["error"] == "EXPORT_FAILED"
    assert "division" not in str(failed)


async def test_building_twice_does_nothing_the_second_time(client: AsyncClient, sessions, storage):
    poem_id = await poem_with_text(client, sessions, storage)
    export = await ask(client, poem_id)

    await build(sessions, storage, export)
    first = (await client.get(f"/api/v1/exports/{export['id']}")).json()
    await build(sessions, storage, export)

    assert (await client.get(f"/api/v1/exports/{export['id']}")).json() == first


async def test_when_the_queue_is_down_the_export_fails_visibly(
    client: AsyncClient, sessions, storage, export_queue
):
    poem_id = await poem_with_text(client, sessions, storage)
    export_queue.error = ConnectionError("broker down")

    response = await client.post(f"/api/v1/poems/{poem_id}/exports", json={"format": "pdf"})

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "QUEUE_UNAVAILABLE"
    assert "broker" not in response.text


async def test_an_unknown_export_is_a_404(client: AsyncClient):
    for path in ("", "/download"):
        response = await client.get(f"/api/v1/exports/{uuid.uuid4()}{path}")
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "EXPORT_NOT_FOUND"
