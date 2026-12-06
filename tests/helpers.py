import io

from httpx import AsyncClient
from PIL import Image


def _png() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (60, 40), "white").save(out, format="PNG")
    return out.getvalue()


PNG = _png()


async def new_poem(client: AsyncClient, title: str = "Marea") -> str:
    return (await client.post("/api/v1/poems", json={"title": title})).json()["id"]


async def new_page(client: AsyncClient, poem_id: str) -> str:
    response = await client.post(
        f"/api/v1/poems/{poem_id}/pages", files={"image": ("p.png", PNG, "image/png")}
    )
    return response.json()["id"]


async def start_job(client: AsyncClient, page_id: str) -> dict:
    return (await client.post(f"/api/v1/pages/{page_id}/transcription-jobs")).json()
