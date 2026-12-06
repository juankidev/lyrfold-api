import uuid

import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.asyncio(loop_scope="session")

URL = "/api/v1/poems"


async def create(client: AsyncClient, **body) -> dict:
    response = await client.post(URL, json=body)
    assert response.status_code == 201, response.text
    return response.json()


async def test_creates_a_draft_poem_with_a_title(client: AsyncClient):
    poem = await create(client, title="  Marea  ")

    assert poem["title"] == "Marea"
    assert poem["status"] == "draft"
    assert uuid.UUID(poem["id"])
    assert poem["created_at"].endswith("Z") or "+00:00" in poem["created_at"]


async def test_allows_a_poem_without_a_title(client: AsyncClient):
    assert (await create(client))["title"] == ""
    assert (await create(client, title=""))["title"] == ""


async def test_rejects_a_title_over_200_characters(client: AsyncClient):
    response = await client.post(URL, json={"title": "x" * 201})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_lists_the_most_recently_updated_poem_first(client: AsyncClient):
    first = await create(client, title="First")
    second = await create(client, title="Second")
    await client.patch(f"{URL}/{first['id']}", json={"title": "First, renamed"})

    titles = [p["title"] for p in (await client.get(URL)).json()]

    assert titles == ["First, renamed", "Second"]
    assert second["id"] in [p["id"] for p in (await client.get(URL)).json()]


async def test_gets_one_poem(client: AsyncClient):
    poem = await create(client, title="Marea")

    response = await client.get(f"{URL}/{poem['id']}")

    assert response.status_code == 200
    assert response.json() == poem


async def test_changes_only_what_is_sent(client: AsyncClient):
    poem = await create(client, title="Marea")

    renamed = (await client.patch(f"{URL}/{poem['id']}", json={"title": "Mar adentro"})).json()
    archived = (await client.patch(f"{URL}/{poem['id']}", json={"status": "archived"})).json()

    assert renamed["title"] == "Mar adentro"
    assert renamed["status"] == "draft"
    assert archived["title"] == "Mar adentro"
    assert archived["status"] == "archived"
    assert archived["updated_at"] >= poem["updated_at"]


async def test_rejects_an_unknown_status(client: AsyncClient):
    poem = await create(client, title="Marea")

    response = await client.patch(f"{URL}/{poem['id']}", json={"status": "published"})

    assert response.status_code == 422


async def test_clearing_the_title_is_done_with_an_empty_string(client: AsyncClient):
    poem = await create(client, title="Marea")

    cleared = (await client.patch(f"{URL}/{poem['id']}", json={"title": ""})).json()

    assert cleared["title"] == ""


async def test_deletes_an_archived_poem(client: AsyncClient):
    poem = await create(client, title="Marea")
    await client.patch(f"{URL}/{poem['id']}", json={"status": "archived"})

    assert (await client.delete(f"{URL}/{poem['id']}")).status_code == 204
    assert (await client.get(f"{URL}/{poem['id']}")).status_code == 404


async def test_a_poem_that_is_not_archived_can_not_be_deleted(client: AsyncClient):
    for status in ("draft", "in_review", "completed"):
        poem = await create(client, title="Marea")
        await client.patch(f"{URL}/{poem['id']}", json={"status": status})

        response = await client.delete(f"{URL}/{poem['id']}")

        assert response.status_code == 409
        assert response.json()["error"]["code"] == "POEM_NOT_ARCHIVED"
        assert (await client.get(f"{URL}/{poem['id']}")).status_code == 200


async def test_reports_a_missing_poem_with_the_standard_error_shape(client: AsyncClient):
    response = await client.get(f"{URL}/{uuid.uuid4()}")

    assert response.status_code == 404
    assert response.json() == {
        "error": {
            "code": "POEM_NOT_FOUND",
            "message": "The poem does not exist.",
            "details": {},
        }
    }


async def test_an_id_that_is_not_a_uuid_is_a_validation_error(client: AsyncClient):
    response = await client.get(f"{URL}/not-a-uuid")

    assert response.status_code == 422
    body = response.json()["error"]
    assert body["code"] == "VALIDATION_ERROR"
    assert "input" not in str(body["details"])  # submitted values are not echoed back
