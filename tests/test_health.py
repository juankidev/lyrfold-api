import pytest
from httpx import ASGITransport, AsyncClient
from src.main import app

pytestmark = pytest.mark.asyncio(loop_scope="session")


async def test_health_does_not_need_the_database():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        response = await http.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
