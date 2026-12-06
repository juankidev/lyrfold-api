import uuid

import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.asyncio(loop_scope="session")

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64
WEBP = b"RIFF\x00\x00\x00\x00WEBP" + b"\x00" * 64


async def new_poem(client: AsyncClient, title: str = "Marea") -> str:
    return (await client.post("/api/v1/poems", json={"title": title})).json()["id"]


async def upload(
    client: AsyncClient,
    poem_id: str,
    data: bytes = PNG,
    name: str = "page.png",
    mime: str = "image/png",
    **form: str,
):
    return await client.post(
        f"/api/v1/poems/{poem_id}/pages",
        files={"image": (name, data, mime)},
        data=form,
    )


async def pages(client: AsyncClient, poem_id: str) -> list[dict]:
    return (await client.get(f"/api/v1/poems/{poem_id}/pages")).json()


async def test_stores_a_photo_as_the_next_page(client: AsyncClient):
    poem_id = await new_poem(client)

    first = await upload(client, poem_id)
    second = await upload(client, poem_id, JPEG, "b.jpg", "image/jpeg")

    assert first.status_code == 201
    assert first.json()["page_number"] == 1
    assert first.json()["rotation"] == 0
    assert first.json()["crop"] is None
    assert second.json()["page_number"] == 2
    assert [p["page_number"] for p in await pages(client, poem_id)] == [1, 2]


async def test_serves_the_original_photo_back(client: AsyncClient):
    poem_id = await new_poem(client)
    page = (await upload(client, poem_id)).json()

    response = await client.get(page["original_image_url"])

    assert response.status_code == 200
    assert response.content == PNG
    assert response.headers["content-type"] == "image/png"
    assert response.headers["x-content-type-options"] == "nosniff"


async def test_trusts_the_bytes_not_the_filename_or_header(client: AsyncClient):
    poem_id = await new_poem(client)

    # A JPEG that claims to be a PNG is stored as what it really is.
    page = (await upload(client, poem_id, JPEG, "lie.png", "image/png")).json()
    served = await client.get(page["original_image_url"])

    assert served.headers["content-type"] == "image/jpeg"


@pytest.mark.parametrize("data", [WEBP, PNG, JPEG])
async def test_accepts_jpeg_png_and_webp(client: AsyncClient, data: bytes):
    poem_id = await new_poem(client)

    assert (await upload(client, poem_id, data)).status_code == 201


async def test_rejects_other_files_even_if_they_look_like_images(client: AsyncClient):
    poem_id = await new_poem(client)

    response = await upload(client, poem_id, b"%PDF-1.7 not an image", "scan.png", "image/png")

    assert response.status_code == 415
    assert response.json()["error"]["code"] == "IMAGE_TYPE_NOT_SUPPORTED"
    assert await pages(client, poem_id) == []


async def test_rejects_an_empty_file(client: AsyncClient):
    poem_id = await new_poem(client)

    response = await upload(client, poem_id, b"")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "IMAGE_EMPTY"


async def test_rejects_a_photo_over_10_mb(client: AsyncClient):
    poem_id = await new_poem(client)

    response = await upload(client, poem_id, PNG + b"\x00" * (10 * 1024 * 1024))

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "IMAGE_TOO_LARGE"


async def test_a_poem_that_does_not_exist_has_no_pages(client: AsyncClient):
    missing = str(uuid.uuid4())

    assert (await upload(client, missing)).status_code == 404
    assert (await client.get(f"/api/v1/poems/{missing}/pages")).status_code == 404


async def test_retaking_replaces_the_page_in_its_place(client: AsyncClient):
    poem_id = await new_poem(client)
    first = (await upload(client, poem_id)).json()
    await upload(client, poem_id)

    again = await upload(client, poem_id, JPEG, "again.jpg", "image/jpeg", replaces=first["id"])

    assert again.status_code == 201
    assert again.json()["page_number"] == 1
    assert again.json()["id"] != first["id"]
    listed = await pages(client, poem_id)
    assert len(listed) == 2
    assert first["id"] not in [p["id"] for p in listed]
    # The old photo is gone with its page; the new one is a new original, not an overwrite.
    assert (await client.get(first["original_image_url"])).status_code == 404


async def test_cannot_replace_a_page_of_another_poem(client: AsyncClient):
    poem_id = await new_poem(client)
    other_page = (await upload(client, await new_poem(client, "Otro"))).json()

    response = await upload(client, poem_id, replaces=other_page["id"])

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "REPLACED_PAGE_INVALID"
    assert await pages(client, poem_id) == []


async def test_turns_and_crops_a_page_without_touching_the_photo(client: AsyncClient):
    poem_id = await new_poem(client)
    page = (await upload(client, poem_id)).json()
    crop = {"x": 0.1, "y": 0.2, "width": 0.5, "height": 0.6}

    response = await client.patch(
        f"/api/v1/pages/{page['id']}", json={"rotation": 90, "crop": crop}
    )

    assert response.status_code == 200
    assert response.json()["rotation"] == 90
    assert response.json()["crop"] == crop
    assert (await client.get(page["original_image_url"])).content == PNG


async def test_a_null_crop_removes_it_but_leaving_it_out_keeps_it(client: AsyncClient):
    poem_id = await new_poem(client)
    page = (await upload(client, poem_id)).json()
    crop = {"x": 0, "y": 0, "width": 0.5, "height": 0.5}
    await client.patch(f"/api/v1/pages/{page['id']}", json={"crop": crop})

    kept = await client.patch(f"/api/v1/pages/{page['id']}", json={"rotation": 180})
    removed = await client.patch(f"/api/v1/pages/{page['id']}", json={"crop": None})

    assert kept.json()["crop"] == crop
    assert removed.json()["crop"] is None


@pytest.mark.parametrize(
    "body",
    [
        {"rotation": 45},
        {"crop": {"x": 0.8, "y": 0, "width": 0.5, "height": 0.5}},  # sticks out of the photo
        {"crop": {"x": 0, "y": 0, "width": 0.01, "height": 0.5}},  # collapses into nothing
        {"page_number": 0},
    ],
)
async def test_rejects_changes_that_make_no_sense(client: AsyncClient, body: dict):
    page = (await upload(client, await new_poem(client))).json()

    response = await client.patch(f"/api/v1/pages/{page['id']}", json=body)

    assert response.status_code == 422


async def test_moves_a_page_and_renumbers_the_rest(client: AsyncClient):
    poem_id = await new_poem(client)
    a = (await upload(client, poem_id)).json()
    b = (await upload(client, poem_id)).json()
    c = (await upload(client, poem_id)).json()

    moved = await client.patch(f"/api/v1/pages/{c['id']}", json={"page_number": 1})

    assert moved.json()["page_number"] == 1
    assert [(p["id"], p["page_number"]) for p in await pages(client, poem_id)] == [
        (c["id"], 1),
        (a["id"], 2),
        (b["id"], 3),
    ]


async def test_cannot_move_a_page_past_the_last_one(client: AsyncClient):
    poem_id = await new_poem(client)
    page = (await upload(client, poem_id)).json()

    response = await client.patch(f"/api/v1/pages/{page['id']}", json={"page_number": 2})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "PAGE_NUMBER_OUT_OF_RANGE"


async def test_deleting_a_page_closes_the_gap_and_removes_its_photo(client: AsyncClient):
    poem_id = await new_poem(client)
    a = (await upload(client, poem_id)).json()
    b = (await upload(client, poem_id)).json()

    assert (await client.delete(f"/api/v1/pages/{a['id']}")).status_code == 204

    assert [(p["id"], p["page_number"]) for p in await pages(client, poem_id)] == [(b["id"], 1)]
    assert (await client.get(a["original_image_url"])).status_code == 404


async def test_an_unknown_page_is_reported_like_any_other_error(client: AsyncClient):
    response = await client.delete(f"/api/v1/pages/{uuid.uuid4()}")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "PAGE_NOT_FOUND"


async def test_the_library_shows_page_count_and_cover(client: AsyncClient):
    with_pages = await new_poem(client, "Con páginas")
    await new_poem(client, "Vacío")
    first = (await upload(client, with_pages)).json()
    await upload(client, with_pages)

    summaries = {p["title"]: p for p in (await client.get("/api/v1/poems")).json()}

    assert summaries["Con páginas"]["page_count"] == 2
    assert summaries["Con páginas"]["cover_image_url"] == first["original_image_url"]
    assert summaries["Vacío"]["page_count"] == 0
    assert summaries["Vacío"]["cover_image_url"] is None


async def test_deleting_a_poem_removes_its_pages_and_photos(client: AsyncClient):
    poem_id = await new_poem(client)
    page = (await upload(client, poem_id)).json()
    await client.patch(f"/api/v1/poems/{poem_id}", json={"status": "archived"})

    assert (await client.delete(f"/api/v1/poems/{poem_id}")).status_code == 204

    assert (await client.get(page["original_image_url"])).status_code == 404
